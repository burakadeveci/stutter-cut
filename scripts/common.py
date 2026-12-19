"""stutter-cut: shared helpers (finding ffmpeg, loading audio, energy strip, time format, Whisper model)."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave

import numpy as np

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

SR = 16000            # analysis audio: 16 kHz mono
STEP = 0.02           # energy strip step: 20 ms
LOUD_DB = -35.0       # '#'
SPEECH_DB = -45.0     # above this counts as speech ('+' and '#')
QUIET_DB = -60.0      # boundary between '-' and '.'

# Whisper tends to "clean up" fillers and repetitions; this prompt pushes it towards verbatim output.
# The prompt MUST be in the spoken language: a prompt in another language pulls Whisper towards that
# language (risk of translation / invented text). Languages not listed get no prompt (prompt_for -> None):
# fillers are caught less often and snippet.py runs a single pass.
# To add a language: real fillers of that language + a one- or two-word repetition + a
# "let me say that again" phrase, all written in that language.
PROMPTS = {
    "tr": "Iıı, şey, yani... ee, bu, bu şekilde. Tekrar ediyorum, tekrar ediyorum.",
    "en": "Umm, so, uh... the, the thing is, I mean... let me, let me say that again.",
    "de": "Ähm, also, äh... das, das ist, ich meine... lass mich, lass mich das nochmal sagen.",
    "fr": "Euh, donc, heu... le, le truc, c'est que... je veux dire, laissez-moi, laissez-moi reformuler.",
    "es": "Eh, entonces, este... el, el tema es, o sea... déjame, déjame decirlo otra vez.",
    "it": "Ehm, quindi, cioè... il, il punto è, voglio dire... lasciatemi, lasciatemi ripetere.",
    "pt": "Hã, então, é... o, o negócio é, quer dizer... deixa eu, deixa eu falar de novo.",
    "nl": "Ehm, dus, eh... het, het punt is, ik bedoel... laat me, laat me dat opnieuw zeggen.",
    "ru": "Эм, ну, э-э... это, это значит, я имею в виду... давайте, давайте я повторю.",
    "pl": "Yyy, więc, eee... to, to jest tak, znaczy... pozwólcie, pozwólcie, że powtórzę.",
    "ar": "اممم، يعني، آه... ال، الموضوع هو، أقصد... دعني، دعني أقول ذلك مرة أخرى.",
    "fa": "اِم، یعنی، چیز... این، این موضوع، منظورم اینه که... بذارید، بذارید دوباره بگم.",
    "az": "Eee, yəni, şey... bu, bu belə, demək istəyirəm... icazə verin, icazə verin təkrar deyim.",
    "ja": "えーと、あの、その… これは、これは、つまり… もう一度、もう一度言います。",
    "zh": "嗯，那个，就是……这个，这个问题是，我的意思是……让我，让我再说一遍。",
    "ko": "음, 그러니까, 어... 이, 이게, 제 말은... 다시, 다시 말씀드리면.",
}


def prompt_for(lang):
    return PROMPTS.get(lang)


def detect_language(model, x, n=5, win=30):
    """Detects the language by voting over n windows spread across the whole recording, not just its start.
    Detection from the first seconds alone once took an English lecture for Turkish (85%).
    Returns (language, average probability, [(window_start, language, probability), ...])."""
    dur = len(x) / SR
    if dur <= win * 1.5:
        starts = [0.0]
    else:
        starts = [dur * (k + 0.5) / n - win / 2 for k in range(n)]
        starts = [min(max(0.0, s), dur - win) for s in starts]
    score, votes = {}, []
    for s in starts:
        clip = x[int(s * SR): int((s + win) * SR)]
        try:
            lang, p, allp = model.detect_language(clip)
        except Exception:
            continue
        votes.append((s, lang, p))
        for l, q in (allp or [(lang, p)]):
            score[l] = score.get(l, 0.0) + q
    if not score:
        return "en", 0.0, votes
    best = max(score, key=score.get)
    return best, score[best] / max(1, len(votes)), votes


# ---------------------------------------------------------------- ffmpeg
def find_ffmpeg():
    try:
        import imageio_ffmpeg
        p = imageio_ffmpeg.get_ffmpeg_exe()
        if p and os.path.exists(p):
            return p
    except Exception:
        pass
    p = shutil.which("ffmpeg")
    if p:
        return p
    hits = sorted(glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\CapCut\Apps\*\ffmpeg.exe")))
    if hits:
        return hits[-1]
    sys.exit("ffmpeg not found. Install: python -m pip install imageio-ffmpeg")


def _fix_fps(f):
    for nominal, exact in ((59.94, 60000 / 1001), (29.97, 30000 / 1001), (23.98, 24000 / 1001), (47.95, 48000 / 1001)):
        if abs(f - nominal) < 0.011:
            return exact
    return f


def fps_arg(fps):
    """Frame rate in the form ffmpeg should get it. NTSC rates go out as exact fractions (29.97 -> 30000/1001);
    a decimal such as 29.97003 makes ffmpeg write a non-standard rate (979001/32666) into the output."""
    for num in (24000, 30000, 48000, 60000, 120000):
        if abs(fps - num / 1001) < 1e-6:
            return f"{num}/1001"
    return f"{fps:.6f}".rstrip("0").rstrip(".")


def probe(ff, path):
    r = subprocess.run([ff, "-hide_banner", "-i", path], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    txt = r.stderr
    info = {"duration": None, "fps": None, "width": None, "height": None,
            "has_audio": False, "audio_rate": None, "bt709": False}
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", txt)
    if m:
        info["duration"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    for line in txt.splitlines():
        if "Video:" in line and info["fps"] is None:
            fm = re.search(r"(\d+(?:\.\d+)?) fps", line)
            if fm:
                info["fps"] = _fix_fps(float(fm[1]))
            rm = re.search(r"(\d{2,5})x(\d{2,5})", line)
            if rm:
                info["width"], info["height"] = int(rm[1]), int(rm[2])
            info["bt709"] = "bt709" in line
        if "Audio:" in line and not info["has_audio"]:
            info["has_audio"] = True
            am = re.search(r"(\d+) Hz", line)
            if am:
                info["audio_rate"] = int(am[1])
    return info


def extract_wav(ff, video, wav_path):
    subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-vn", "-ac", "1",
                    "-ar", str(SR), wav_path], check=True)


def stream_time(ff, path, which):
    """Real duration of one stream (v or a): the last time= value ffmpeg reports when writing to null."""
    args = [ff, "-hide_banner", "-nostats", "-i", path, "-map", f"0:{which}"]
    args += (["-c", "copy"] if which == "v" else []) + ["-f", "null", "-"]
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    ts = re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
    if not ts:
        return None
    h, m, s = ts[-1]
    return int(h) * 3600 + int(m) * 60 + float(s)


def video_frames(ff, path):
    """Number of frames in the first video stream (packets are counted, nothing is decoded).
    stream_time(..., "v") reports where the last packet STARTS in decode order: up to two frames short of the
    real length, which is 0.2 s at 10 fps. For a constant-rate file, frames / fps is the exact length."""
    r = subprocess.run([ff, "-hide_banner", "-nostats", "-i", path, "-map", "0:v:0", "-c", "copy", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    n = re.findall(r"frame=\s*(\d+)", r.stderr)
    return int(n[-1]) if n else None


# ---------------------------------------------------------------- work folder
def default_workdir(video):
    stem = os.path.splitext(os.path.basename(video))[0]
    return os.path.join(tempfile.gettempdir(), "stutter-cut", stem)


def save_meta(work, meta):
    with open(os.path.join(work, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)


def load_meta(work):
    p = os.path.join(work, "meta.json")
    if not os.path.exists(p):
        sys.exit(f"meta.json missing: run transcribe.py first (work folder: {work})")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def resolve_work(arg_work, video=None):
    if arg_work:
        return os.path.abspath(arg_work)
    if video:
        return default_workdir(video)
    sys.exit("pass --work (the work folder printed by transcribe.py)")


def load_words(work):
    with open(os.path.join(work, "transcript.json"), encoding="utf-8") as f:
        d = json.load(f)
    return [w for s in d["segments"] for w in s["words"]]


# ---------------------------------------------------------------- audio / energy
def load_wav(path):
    with wave.open(path, "rb") as wf:
        assert wf.getframerate() == SR and wf.getnchannels() == 1 and wf.getsampwidth() == 2, "unexpected wav format"
        return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def envelope(x):
    hop = int(STEP * SR)
    n = len(x) // hop
    return 20 * np.log10(np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-9)


def speech_segments(env, min_len=0.06):
    """Speech blocks: uninterrupted runs above SPEECH_DB lasting at least min_len (short clicks/breaths are dropped)."""
    mask = env > SPEECH_DB
    segs, st = [], None
    min_frames = max(1, int(round(min_len / STEP)))
    for i, v in enumerate(np.append(mask, False)):
        if v and st is None:
            st = i
        elif not v and st is not None:
            if i - st >= min_frames:
                segs.append((st * STEP, i * STEP))
            st = None
    return segs


def strip_line(env, a, b, marks=None):
    """20 ms audio strip. '#' > -35 dB, '+' -35..-45, '-' -45..-60, '.' silent; '|' every 0.5 s (counted from a)."""
    marks = marks or {}
    i0, i1 = int(round(a / STEP)), int(round(b / STEP))
    mark_idx = {int(round(t / STEP)): ch for t, ch in marks.items()}
    out = []
    for k, i in enumerate(range(i0, i1)):
        if k and k % 25 == 0:
            out.append("|")
        if i in mark_idx:
            out.append(mark_idx[i])
            continue
        v = env[i] if 0 <= i < len(env) else -200
        out.append("#" if v > LOUD_DB else "+" if v > SPEECH_DB else "-" if v > QUIET_DB else ".")
    return "".join(out)


# ---------------------------------------------------------------- time
def parse_t(s):
    s = str(s).strip()
    parts = s.split(":")
    v = 0.0
    for p in parts:
        v = v * 60 + float(p)
    return v


def fmt_t(v, dec=2):
    neg = v < 0
    v = round(abs(v), dec)          # round first: 4:59.96 -> "5:00.0" (not "4:60.0")
    h, rem = divmod(v, 3600)
    m, s = divmod(rem, 60)
    w = 3 + dec if dec else 2
    body = f"{int(m):02d}:{s:0{w}.{dec}f}" if h else f"{int(m)}:{s:0{w}.{dec}f}"
    if h:
        body = f"{int(h)}:{body}"
    return ("-" if neg else "") + body


def parse_range(r):
    a, b = r.split("-", 1)
    return parse_t(a), parse_t(b)


# ---------------------------------------------------------------- Whisper
def load_model(name="medium"):
    from faster_whisper import WhisperModel
    threads = max(1, (os.cpu_count() or 4) - 2)
    return WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=threads)


def transcribe_clip(model, x, a, b, lang, prompt=None, words=True):
    """Transcribes x[a:b] on its own; word times are absolute (times in the video)."""
    clip = x[max(0, int(a * SR)): int(b * SR)]
    segs, _ = model.transcribe(clip, language=lang, beam_size=5, word_timestamps=words, vad_filter=False,
                               condition_on_previous_text=False, initial_prompt=prompt)
    out = []
    for s in segs:
        if words:
            out += [(a + w.start, a + w.end, w.word.strip()) for w in (s.words or [])]
        else:
            out.append((a + s.start, a + s.end, s.text.strip()))
    return out
