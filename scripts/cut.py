"""Step 6: applies the cuts in plan.json and writes a NEW file (never touches the original, never overwrites).

The video is re-encoded with H.264 (CRF 20): cuts land exactly on frames and audio/video stay in sync.
Each join gets a 10 ms audio fade (prevents clicks, inaudible); there is no visual transition (hard cut).

Usage: python cut.py --work DIR [--only 1,3,5] [--out OUTPUT.mp4] [--crf 20] [--preset medium]
Default output: <name>_cut.mp4 in the video's folder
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
ap.add_argument("--plan")
ap.add_argument("--only", help="only the cuts with these names (comma-separated)")
ap.add_argument("--out")
ap.add_argument("--crf", default="20")
ap.add_argument("--preset", default="medium")
ap.add_argument("--declick", type=float, default=0.01)
a = ap.parse_args()

work = os.path.abspath(a.work)
plan = json.load(open(a.plan or os.path.join(work, "plan.json"), encoding="utf-8"))
meta = C.load_meta(work)
cuts = plan["cuts"]
if a.only:
    names = [n.strip() for n in a.only.split(",")]
    missing = [n for n in names if n not in {c["name"] for c in cuts}]
    if missing:
        sys.exit(f"cut names not in the plan: {missing}")
    cuts = [c for c in cuts if c["name"] in names]
cuts = sorted(cuts, key=lambda c: c["start_frame"])

src = plan["video"]
stem, _ = os.path.splitext(os.path.basename(src))
out = os.path.abspath(a.out or os.path.join(os.path.dirname(src), f"{stem}_cut.mp4"))
if os.path.abspath(out) == os.path.abspath(src):
    sys.exit("the output cannot be the original file")
if os.path.exists(out):
    sys.exit(f"output already exists, not overwriting: {out}  (give another name with --out, or ask the user)")

fps, dur = plan["fps"], plan["duration"]
keeps, cur = [], 0.0
for c in cuts:
    keeps.append((cur, c["start_frame"] / fps))
    cur = c["end_frame"] / fps
keeps.append((cur, None))

parts, labels = [], []
F = a.declick
for i, (s, e) in enumerate(keeps):
    end_opt = f":end={e:.6f}" if e is not None else ""
    seg_len = (e if e is not None else dur) - s
    parts.append(f"[0:v]trim=start={s:.6f}{end_opt},setpts=PTS-STARTPTS[v{i}]")
    fade = f",afade=t=in:d={F},afade=t=out:st={max(0.0, seg_len - F):.6f}:d={F}" if F > 0 else ""
    parts.append(f"[0:a]atrim=start={s:.6f}{end_opt},asetpts=PTS-STARTPTS{fade}[a{i}]")
    labels.append(f"[v{i}][a{i}]")
fc = ";".join(parts) + ";" + "".join(labels) + f"concat=n={len(keeps)}:v=1:a=1[v][a]"

removed = sum((c["end_frame"] - c["start_frame"]) / fps for c in cuts)
record = {"out": out, "video": src, "fps": fps, "cuts": cuts, "removed": removed, "expected_duration": dur - removed}
with open(os.path.join(work, "cut_record.json"), "w", encoding="utf-8") as f:
    json.dump(record, f, ensure_ascii=False, indent=1)
# keep a record per version as well: map_time.py converts the user's feedback times using the version they watched
with open(os.path.join(work, f"cut_record_{os.path.splitext(os.path.basename(out))[0]}.json"), "w", encoding="utf-8") as f:
    json.dump(record, f, ensure_ascii=False, indent=1)
print(f"{len(cuts)} cut(s), removed {removed:.2f} s, expected duration {C.fmt_t(dur - removed)}\noutput: {out}", flush=True)

ff = C.find_ffmpeg()
fps_arg = f"{fps:.6f}".rstrip("0").rstrip(".")
cmd = [ff, "-hide_banner", "-nostdin", "-n", "-loglevel", "warning", "-stats", "-stats_period", "15", "-i", src, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
       "-c:v", "libx264", "-preset", a.preset, "-crf", str(a.crf), "-pix_fmt", "yuv420p", "-r", fps_arg]
if meta.get("bt709"):
    cmd += ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]
cmd += ["-c:a", "aac", "-b:a", "192k"]
if meta.get("audio_rate"):
    cmd += ["-ar", str(meta["audio_rate"])]
cmd += ["-movflags", "+faststart", out]
rc = subprocess.run(cmd).returncode
print("ENCODING DONE" if rc == 0 else f"ERROR: ffmpeg exit code {rc} (delete the partial output and try again)", flush=True)
sys.exit(rc)
