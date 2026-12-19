"""Shows the words (start-end) and the 20 ms audio strip for a time range.

Strip: '#' > -35 dB speech, '+' -35..-45, '-' -45..-60 (breath / weak sound), '.' silence;
'|' every 0.5 s from the start of the range. One line per 5 seconds.

Usage: python strip.py --work DIR 7:25.8-7:28.8 [...]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True)
ap.add_argument("ranges", nargs="+")
a = ap.parse_args()

work = os.path.abspath(a.work)
W = C.load_words(work)
env = C.envelope(C.load_wav(os.path.join(work, "audio.wav")))
for r in a.ranges:
    s, e = C.parse_range(r)
    ws = " ".join(f"{w['w'].strip()}({C.fmt_t(w['s'])}-{C.fmt_t(w['e'])})" for w in W if w["e"] >= s and w["s"] <= e)
    print(f"=== {r}: {ws}")
    t = s
    while t < e:
        t2 = min(e, t + 5.0)
        print(f"   {C.fmt_t(t)}  {C.strip_line(env, t, t2)}")
        t = t2
