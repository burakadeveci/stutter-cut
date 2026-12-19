"""Step 3: transcribes suspicious stretches again ON THEIR OWN (twice: plain + filler-prompted).

When the whole recording is transcribed, Whisper often skips half sentences like "er, what I mean is...";
given a short clip on its own, it usually catches them. Word times are absolute times in the video.

Usage: python snippet.py --work DIR 6:01.5-6:15 3:29.5-3:40 ...
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True)
ap.add_argument("ranges", nargs="+")
ap.add_argument("--model")
a = ap.parse_args()

work = os.path.abspath(a.work)
meta = C.load_meta(work)
lang = meta.get("language", "en")
x = C.load_wav(os.path.join(work, "audio.wav"))
model = C.load_model(a.model or meta.get("model", "medium"))
# The filler prompt must be in the spoken language; a prompt in another language pulls Whisper towards it.
# If there is no prompt for this language, run a single pass.
passes = [("plain", None)]
if C.prompt_for(lang):
    passes.append(("filler-prompt", C.prompt_for(lang)))
else:
    print(f"NOTE: no filler prompt for '{lang}', running the plain pass only.", flush=True)
for r in a.ranges:
    s, e = C.parse_range(r)
    for label, prompt in passes:
        words = C.transcribe_clip(model, x, s, e, lang, prompt)
        print(f"{r} ({label}): " + " ".join(f"[{C.fmt_t(ws)}]{w}" for ws, we, w in words), flush=True)
