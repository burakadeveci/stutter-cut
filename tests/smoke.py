"""Smoke test without a speech model: runs every script that does not need Whisper on a generated clip.

It makes a short clip in which tone bursts stand in for speech, writes the work folder that transcribe.py
would write (meta.json, audio.wav, a hand-made transcript.json), then runs candidates, strip, snap,
framediff, cut and map_time and checks the cut file: frame count, video length and audio length.
transcribe.py, snippet.py and verify.py need the Whisper model and are not run here.

Usage: python tests/smoke.py        (exit code 0 = passed)
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import common as C  # noqa: E402

# "speech" (a tone) is on in these ranges; the rest is digital silence
BURSTS = [(1.0, 3.0), (4.0, 5.0), (7.0, 9.0), (13.0, 14.5)]
WORDS = [["this", "is", "the", "first"], ["and", "then"], ["and", "then", "we", "continue"], ["the", "end"]]
DURATION = 15.5
CUTS = ["1@0:04.0-0:07.0", "2@~0:11"]      # drop the abandoned second burst; shorten the 4 s pause
failures = []


def check(ok, what):
    print(("ok    " if ok else "FAIL  ") + what, flush=True)
    if not ok:
        failures.append(what)


def run(script, *args, expect=None):
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = r.stdout + r.stderr
    ok = r.returncode == 0 and (expect is None or expect in out)
    check(ok, f"{script} runs" + (f" and prints '{expect}'" if expect else ""))
    if not ok:
        print(out)
    return out


# ---------------------------------------------------------------- helpers that need no files
check(C.fps_arg(30000 / 1001) == "30000/1001" and C.fps_arg(60000 / 1001) == "60000/1001", "NTSC rates stay exact fractions")
check(C.fps_arg(25.0) == "25" and C.fps_arg(60.0) == "60", "whole rates stay whole")
check(C.fmt_t(299.96, 1) == "5:00.0" and C.fmt_t(3725.5) == "1:02:05.50", "time formatting")
check(abs(C.parse_t("1:02:05.5") - 3725.5) < 1e-9 and C.parse_range("1:10-1:40.5") == (70.0, 100.5), "time parsing")

with tempfile.TemporaryDirectory(prefix="stutter-cut-smoke-") as tmp:
    ff = C.find_ffmpeg()
    video = os.path.join(tmp, "clip one.mkv")          # a space in the name, as in real file names
    work = os.path.join(tmp, "work")
    os.makedirs(work)

    # ------------------------------------------------------------ the clip: 29.97 fps, tone bursts
    speech = "+".join(f"between(t,{a},{b})" for a, b in BURSTS)
    subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate=30000/1001:duration={DURATION}",
                    "-f", "lavfi", "-i", f"sine=frequency=220:sample_rate=48000:duration={DURATION}",
                    "-af", f"volume=0:enable='not({speech})'",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", video], check=True)

    # ------------------------------------------------------------ the work folder transcribe.py would write
    meta = C.probe(ff, video)
    meta.update(video=video, language="en", model="base")
    check(meta["has_audio"] and abs(meta["fps"] - 30000 / 1001) < 1e-6 and (meta["width"], meta["height"]) == (320, 180),
          "probe reads fps, size and audio of the clip")
    C.save_meta(work, meta)
    C.extract_wav(ff, video, os.path.join(work, "audio.wav"))
    segments = []
    for (a, b), words in zip(BURSTS, WORDS):
        step = (b - a) / len(words)
        ws = [{"s": round(a + k * step, 2), "e": round(a + (k + 1) * step, 2), "w": " " + w, "p": 1.0}
              for k, w in enumerate(words)]
        segments.append({"s": a, "e": b, "text": " " + " ".join(words), "words": ws})
    with open(os.path.join(work, "transcript.json"), "w", encoding="utf-8") as f:
        json.dump({"language": "en", "segments": segments}, f)

    segs = C.speech_segments(C.envelope(C.load_wav(os.path.join(work, "audio.wav"))))
    check(len(segs) == len(BURSTS) and all(abs(s - a) < 0.1 and abs(e - b) < 0.1 for (s, e), (a, b) in zip(segs, BURSTS)),
          f"the energy strip finds the {len(BURSTS)} bursts where they are")

    # ------------------------------------------------------------ the scripts
    run("candidates.py", "--work", work, expect="SILENCE")
    run("strip.py", "--work", work, "0:00-0:05", expect="#")
    run("snap.py", "--work", work, *CUTS, expect="0 warning(s)")
    run("framediff.py", "--work", work)
    run("cut.py", "--work", work, expect="ENCODING DONE")
    run("map_time.py", "--work", work, "0:05", "0:08")

    # ------------------------------------------------------------ the cut file
    out = os.path.join(tmp, "clip one_cut.mp4")
    check(os.path.exists(out), "the output is written next to the source as <name>_cut.mp4")
    if os.path.exists(out) and os.path.exists(os.path.join(work, "plan.json")):
        with open(os.path.join(work, "plan.json"), encoding="utf-8") as f:
            plan = json.load(f)
        fps = plan["fps"]
        removed = sum(c["end_frame"] - c["start_frame"] for c in plan["cuts"])
        check(abs(removed / fps - 6.0) < 0.1, f"the plan removes about 6 s ({removed / fps:.2f} s)")
        src_frames, out_frames = C.video_frames(ff, video), C.video_frames(ff, out)
        check(out_frames == src_frames - removed, f"frame-exact cut: {src_frames} - {removed} = {out_frames} frames")
        at = C.stream_time(ff, out, "a")
        check(at is not None and abs(at - out_frames / fps) <= 0.1, f"audio and video have the same length ({at} s, {out_frames / fps:.2f} s)")
        info = C.probe(ff, out)
        check(abs(info["fps"] - fps) < 1e-6 and abs(info["duration"] - plan["expected_duration"]) <= 0.15,
              "the output keeps the frame rate and has the expected duration")
        again = subprocess.run([sys.executable, os.path.join(SCRIPTS, "cut.py"), "--work", work], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
        check(again.returncode != 0 and "not overwriting" in again.stdout + again.stderr, "cut.py refuses to overwrite an existing output")

print(f"\n{'FAILED: ' + str(len(failures)) + ' check(s)' if failures else 'SMOKE TEST PASSED'}")
sys.exit(1 if failures else 0)
