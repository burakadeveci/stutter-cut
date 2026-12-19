"""For every cut: is the screen the same at the start and the end of the cut (only camera/cursor moves), or does the page change?

If the page changes (scrolling, slide change), a hard cut makes the screen jump; tell the user.
--exclude leaves the camera box out of the comparison: fractions x0,y0,x1,y1 (e.g. bottom-left camera: 0,0.67,0.17,1).

Usage: python framediff.py --work DIR [--plan plan.json] [--exclude 0,0.67,0.17,1]
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True)
ap.add_argument("--plan")
ap.add_argument("--exclude")
a = ap.parse_args()

work = os.path.abspath(a.work)
plan = json.load(open(a.plan or os.path.join(work, "plan.json"), encoding="utf-8"))
ff = C.find_ffmpeg()
Wd, Hd = 480, 270


def grab(t):
    raw = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-ss", f"{max(0, t):.3f}", "-i", plan["video"],
                          "-frames:v", "1", "-vf", f"scale={Wd}:{Hd},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    img = np.frombuffer(raw, np.uint8)[: Wd * Hd].reshape(Hd, Wd).astype(np.int16).copy()
    if a.exclude:
        x0, y0, x1, y1 = [float(v) for v in a.exclude.split(",")]
        img[int(y0 * Hd): int(y1 * Hd), int(x0 * Wd): int(x1 * Wd)] = 0
    return img


for c in plan["cuts"]:
    d = np.abs(grab(c["start"] - 1 / plan["fps"]) - grab(c["end"]))
    pct = (d > 25).mean() * 100
    verdict = "same screen" if pct < 2 else "PAGE CHANGES -> the screen jumps at the cut"
    print(f"[{c['name']}] {C.fmt_t(c['start'])} -> {C.fmt_t(c['end'])}: changed pixels {pct:4.1f}%  {verdict}")
