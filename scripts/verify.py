"""Step 7: verifies the cut video.

- Is the duration as expected, are the audio and video streams the same length?
- The audio BEFORE and AFTER every join is transcribed SEPARATELY (transcribed in one window, Whisper may move
  the first word to before the join and make it look "clipped"; separate windows tell the two apart)
- Audio strip around each join ('^' is the join); speech closer than 0.12 s to the join gives a NARROW warning
- Total silence at each join; under 0.7 s gives a SHORT GAP warning (target ~1 s)
- joins.png: frames right before/after every join (look at it with Read)

Usage: python verify.py --work DIR
"""
import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True)
a = ap.parse_args()

work = os.path.abspath(a.work)
rec = json.load(open(os.path.join(work, "cut_record.json"), encoding="utf-8"))
meta = C.load_meta(work)
out, fps = rec["out"], rec["fps"]
ff = C.find_ffmpeg()
if not os.path.exists(out):
    sys.exit(f"output missing: {out}")

info = C.probe(ff, out)
# the output has a constant frame rate, so frames / fps is the exact video length
nf, at = C.video_frames(ff, out), C.stream_time(ff, out, "a")
vt = nf / fps if nf else None
exp = rec["expected_duration"]
ok_dur = info["duration"] is not None and abs(info["duration"] - exp) <= 0.15
ok_sync = vt is not None and at is not None and abs(vt - at) <= 0.1
print(f"duration: {C.fmt_t(info['duration'])} (expected {C.fmt_t(exp)}) -> {'OK' if ok_dur else 'PROBLEM'}")
print(f"streams: video {'?' if vt is None else f'{vt:.2f}'} s ({nf} frames), audio {at} s -> {'OK' if ok_sync else 'PROBLEM'}")
print(f"file: {os.path.getsize(out) / 1e6:.1f} MB, {info['width']}x{info['height']}, {info['fps']:.2f} fps\n")

wav = os.path.join(work, "out_audio.wav")
C.extract_wav(ff, out, wav)
x = C.load_wav(wav)
env = C.envelope(x)
model = C.load_model(meta.get("model", "medium"))
lang = meta.get("language", "en")

joins, removed = [], 0.0
for c in rec["cuts"]:
    s, e = c["start_frame"] / fps, c["end_frame"] / fps
    joins.append((c["name"], s - removed, s, e))
    removed += e - s


def text(a_, b_):
    return " ".join(t for _, _, t in C.transcribe_clip(model, x, a_, b_, lang, None, words=False))


out_segs = C.speech_segments(env)
narrow = short = 0
for name, j, s, e in joins:
    print(f"=== [{name}] at {C.fmt_t(j)} in the new video  (removed {C.fmt_t(s)} -> {C.fmt_t(e)} in the original)")
    print(f"   BEFORE: ...{text(max(0, j - 5), j)}")
    print(f"   AFTER : {text(j, j + 5)}...")
    print(f"   strip : {C.strip_line(env, j - 1.5, j + 1.5, {j: '^'})}", flush=True)
    before = [seg for seg in out_segs if seg[1] <= j + 0.02]
    after = [seg for seg in out_segs if seg[0] >= j - 0.02]
    pre = j - before[-1][1] if before else 9.9
    post = after[0][0] - j if after else 9.9
    print(f"   gap   : {pre + post:.2f} s of silence ({pre:.2f} before + {post:.2f} after)")
    if pre + post < 0.7:
        short += 1
        print("   SHORT GAP: under 0.7 s; joins like this felt 'too sharp' in real use (target ~1 s). "
              "If there is enough silence on both sides of the cut, widen it with snap.py", flush=True)
    if pre < 0.12 or post < 0.12:
        narrow += 1
        print(f"   NARROW: speech ends {pre:.2f} s before / starts {post:.2f} s after the join "
              f"-> a word edge may be clipped; ask the user to listen to this spot", flush=True)

# frames at the joins
fr_dir = os.path.join(work, "join_frames")
os.makedirs(fr_dir, exist_ok=True)
for f in os.listdir(fr_dir):
    os.remove(os.path.join(fr_dir, f))
k = 0
for _, j, _, _ in joins:
    for t in (max(0, j - 2 / fps), j + 2 / fps):
        subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i", out, "-frames:v", "1",
                        "-vf", "scale=640:-2", os.path.join(fr_dir, f"j_{k:03d}.png")], check=True)
        k += 1
sheet = os.path.join(work, "joins.png")
subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-start_number", "0", "-i", os.path.join(fr_dir, "j_%03d.png"),
                "-vf", f"tile=2x{len(joins)}", "-frames:v", "1", sheet], check=True)
print(f"\nframes (left: just before the join, right: just after; row order = cut order): {sheet}")
print(f"narrow joins: {narrow}, short gaps (<0.7 s): {short}")
print("OVERALL:", "OK" if ok_dur and ok_sync else "PROBLEMS")
print("Note: BEFORE/AFTER texts come from Whisper without a prompt and may mishear words; don't quote them to the user, "
      "use them only to decide whether a word was clipped at a join.")
