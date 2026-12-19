"""Converts times in the cut video to times in the original video.

Users usually give feedback in the time of the CUT video they watched ("there's a stumble at 1:36").
New cuts are always planned on the original; this script moves those times to the original and names the
nearest join (a leftover stumble is often right next to a join).

Usage: python map_time.py --work DIR [--record NAME] 0:43 1:36 11:00
  --record: which output the times refer to (e.g. "..._cut_v2"); default: the last encoded version (cut_record.json).
  cut.py keeps a record per version as cut_record_<output name>.json.
"""
import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True)
ap.add_argument("--record")
ap.add_argument("times", nargs="+")
a = ap.parse_args()

work = os.path.abspath(a.work)
path = os.path.join(work, "cut_record.json")
if a.record:
    hits = [p for p in glob.glob(os.path.join(work, "cut_record_*.json")) if a.record.lower() in os.path.basename(p).lower()]
    if len(hits) != 1:
        found = [os.path.basename(p) for p in glob.glob(os.path.join(work, "cut_record_*.json"))]
        sys.exit(f"{len(hits)} records match '{a.record}'; available records: {found}")
    path = hits[0]
rec = json.load(open(path, encoding="utf-8-sig"))
fps = rec["fps"]
cuts = sorted(rec["cuts"], key=lambda c: c["start_frame"])

joins, removed = [], 0.0
for c in cuts:
    s, e = c["start_frame"] / fps, c["end_frame"] / fps
    joins.append({"name": c["name"], "new": s - removed, "start": s, "end": e, "before": removed})
    removed += e - s

print(f"record: {os.path.basename(path)}  (output: {os.path.basename(rec['out'])})")
for t in a.times:
    tn = C.parse_t(t)
    before = 0.0
    for j in joins:
        if tn < j["new"]:
            break
        before = j["before"] + (j["end"] - j["start"])
    orig = tn + before
    near = min(joins, key=lambda j: abs(j["new"] - tn)) if joins else None
    note = ""
    if near and abs(near["new"] - tn) <= 5:
        note = (f"   <- {tn - near['new']:+.1f} s from join {near['name']} (join at {C.fmt_t(near['new'])} in the new video; "
                f"{C.fmt_t(near['start'])} -> {C.fmt_t(near['end'])} was removed from the original)")
    print(f"new {C.fmt_t(tn)}  ->  original {C.fmt_t(orig)}{note}")
