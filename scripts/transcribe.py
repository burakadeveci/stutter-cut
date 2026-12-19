"""Step 1: extracts the audio, detects the language, transcribes with word timestamps.

Usage: python transcribe.py VIDEO [--work DIR] [--model medium] [--lang auto] [--chunk 300]
Output (in the work folder): audio.wav, meta.json, transcript.json, transcript.txt, parts/ (per-chunk results)
If it stops halfway, run the same command again: finished chunks are skipped.
"""
import argparse
import gc
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("video")
ap.add_argument("--work")
ap.add_argument("--model", default="medium")
ap.add_argument("--lang", default="auto")
ap.add_argument("--chunk", type=float, default=300.0, help="chunk length (s); 0 = a single chunk")
a = ap.parse_args()

video = os.path.abspath(a.video)
if not os.path.exists(video):
    sys.exit(f"video not found: {video}")
work = C.resolve_work(a.work, video)
os.makedirs(work, exist_ok=True)
print("work folder:", work, flush=True)

ff = C.find_ffmpeg()
meta = C.probe(ff, video)
meta["video"] = video
if not meta["has_audio"]:
    sys.exit("the video has no audio stream; this method relies on speech")
print(f"video: {C.fmt_t(meta['duration'])}, {meta['width']}x{meta['height']}, {meta['fps']:.3f} fps", flush=True)

wav = os.path.join(work, "audio.wav")
C.extract_wav(ff, video, wav)
x = C.load_wav(wav)

t0 = time.time()
model = C.load_model(a.model)
lang = a.lang
if lang == "auto":
    lang, p, votes = C.detect_language(model, x)
    print(f"language: {lang} (average {p * 100:.0f}%; windows: "
          + ", ".join(f"{C.fmt_t(s, 0)}={l} {q * 100:.0f}%" for s, l, q in votes) + ")", flush=True)
    if p < 0.9 or len({l for _, l, _ in votes}) > 1:
        print("WARNING: language detection is uncertain. If you know the spoken language, force it with --lang "
              "(e.g. --lang en). Check the first lines: if they look invented or translated, stop.", flush=True)
else:
    print(f"language: {lang} (given)", flush=True)
if not C.prompt_for(lang):
    print(f"NOTE: no filler prompt for '{lang}'; fillers like 'uh' and repetitions are caught less often "
          f"(a prompt in that language can be added to PROMPTS in common.py).", flush=True)
meta.update(language=lang, model=a.model)
C.save_meta(work, meta)


def split_points(x, chunk, search=30.0):
    """Splits the audio into ~chunk s pieces; each boundary goes to the middle of the longest silence within
    +-search s of the target (so no word is cut in half)."""
    dur = len(x) / C.SR
    if chunk <= 0 or dur <= chunk * 1.5:
        return [0.0, dur]
    segs = C.speech_segments(C.envelope(x))
    gaps = [(segs[i][1], segs[i + 1][0]) for i in range(len(segs) - 1)]
    pts, t = [0.0], chunk
    while t < dur - chunk * 0.5:
        near = [g for g in gaps if t - search <= (g[0] + g[1]) / 2 <= t + search]
        if near:
            g = max(near, key=lambda g: g[1] - g[0])
            pts.append(round((g[0] + g[1]) / 2, 2))
        else:
            pts.append(float(t))
        t = pts[-1] + chunk
    pts.append(dur)
    return pts


# Transcribe chunk by chunk: feeding 20 minutes of audio at once needed ~5 GB of memory and crawled for hours
# when memory was tight. Each chunk is saved to its own file; if the job stops, rerunning the same command
# skips the finished chunks.
parts_dir = os.path.join(work, "parts")
os.makedirs(parts_dir, exist_ok=True)
pts = split_points(x, a.chunk)
print(f"{len(pts) - 1} chunk(s), boundaries: " + (", ".join(C.fmt_t(p, 1) for p in pts[1:-1]) or "none"), flush=True)
out = []
with open(os.path.join(work, "transcript.txt"), "w", encoding="utf-8") as ft:
    for i in range(len(pts) - 1):
        s0, s1 = pts[i], pts[i + 1]
        pf = os.path.join(parts_dir, f"part_{i:02d}_{s0:.2f}_{s1:.2f}_{lang}.json")
        if os.path.exists(pf):
            with open(pf, encoding="utf-8") as f:
                part = json.load(f)
            print(f"-- chunk {i + 1} already done, skipping ({C.fmt_t(s0)} - {C.fmt_t(s1)})", flush=True)
        else:
            print(f"-- chunk {i + 1}/{len(pts) - 1}: {C.fmt_t(s0)} - {C.fmt_t(s1)}", flush=True)
            clip = x[int(s0 * C.SR): int(s1 * C.SR)]
            segments, _ = model.transcribe(clip, language=lang, beam_size=5, word_timestamps=True, vad_filter=False,
                                           condition_on_previous_text=False, initial_prompt=C.prompt_for(lang))
            part = []
            for s in segments:
                words = [{"s": round(s0 + w.start, 2), "e": round(s0 + w.end, 2), "w": w.word, "p": round(w.probability, 2)}
                         for w in (s.words or [])]
                part.append({"s": round(s0 + s.start, 2), "e": round(s0 + s.end, 2), "text": s.text, "words": words})
                print(f"[{C.fmt_t(s0 + s.start)} - {C.fmt_t(s0 + s.end)}] {s.text.strip()}", flush=True)
            with open(pf + ".tmp", "w", encoding="utf-8") as f:
                json.dump(part, f, ensure_ascii=False)
            os.replace(pf + ".tmp", pf)
            del segments, clip
            gc.collect()
        for s in part:
            ft.write(f"[{C.fmt_t(s['s'])} - {C.fmt_t(s['e'])}] {s['text'].strip()}\n")
        ft.flush()
        out += part

with open(os.path.join(work, "transcript.json"), "w", encoding="utf-8") as fj:
    json.dump({"language": lang, "segments": out}, fj, ensure_ascii=False, indent=1)
print(f"DONE: {len(out)} segments, {time.time() - t0:.0f} s. Work folder: {work}", flush=True)
