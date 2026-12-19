"""Step 4: places cuts inside silences using the audio energy, aligns them to frames, writes plan.json.

Each cut is given as "NAME@A-B":
  A = start time of the FIRST word to discard
  B = start time of the first word to KEEP after the cut (the clean retake)
The script finds the speech blocks A and B belong to:
  cut start = end of the last kept speech + min(--pre, half the gap)
  cut end   = start of the resumed speech - min(--post, half the gap)
Whisper word times can drift 0.1-0.4 s, so every cut prints an energy strip: '[' where the cut starts,
']' where it ends. '[' must sit in silence AFTER the kept speech, ']' in silence RIGHT BEFORE the resumed speech.
Exact times by hand: "NAME@!7:27.55-7:47.53" (only aligned to frames).
To SHORTEN a long pause (without dropping words): "NAME@~13:18.2" -> keeps --pre from the start and --post
from the end of the silence around that moment and drops the middle.

Default --pre 0.5 / --post 0.5 leaves ~1 s of silence at the join. Joins with 0.5 s of silence felt
"too sharp", like jump cuts, in real use; ~1 s sounds like a natural breath or sentence break.

Usage: python snap.py --work DIR "1@2:01.18-2:23.0" "2@6:03.66-6:14.16" "3@~9:58.9" ... [--pre 0.5] [--post 0.5]
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True)
ap.add_argument("cuts", nargs="+")
ap.add_argument("--pre", type=float, default=0.50, help="silence to keep after the kept speech (s)")
ap.add_argument("--post", type=float, default=0.50, help="silence to keep before the resumed speech (s)")
ap.add_argument("--out")
a = ap.parse_args()

work = os.path.abspath(a.work)
meta = C.load_meta(work)
fps = meta["fps"]
W = C.load_words(work)
env = C.envelope(C.load_wav(os.path.join(work, "audio.wav")))
segs = C.speech_segments(env)


def seg_index_for(t):
    """The first speech block that contains t or starts after t."""
    for k, (s, e) in enumerate(segs):
        if e > t:
            return k
    return None


def words_text(ws):
    return " ".join(w["w"].strip() for w in ws)


GUARD = 0.12   # never get closer than this to discarded sound


def room(gap):
    """Silence usable on one side: its far end borders discarded sound, so leave GUARD there;
    in very short gaps (words almost touching) sit in the middle of the gap."""
    return gap - GUARD if gap > 2 * GUARD else gap / 2


def balance(avail_pre, avail_post):
    """Leave ~(pre+post) of silence at the join in total; if one side lacks room, give the shortfall to the other."""
    pre, post = min(a.pre, avail_pre), min(a.post, avail_post)
    short = a.pre + a.post - pre - post
    if short > 0:
        add = min(short, avail_pre - pre)
        pre, short = pre + add, short - add
        post += min(short, avail_post - post)
    return pre, post


plan_cuts, warnings_total = [], 0
for spec in a.cuts:
    name, rng = spec.split("@", 1) if "@" in spec else (str(len(plan_cuts) + 1), spec)
    exact = rng.startswith("!")
    pause = rng.startswith("~")
    if pause:
        A = B = C.parse_t(rng[1:])
    else:
        A, B = C.parse_range(rng.lstrip("!"))
    warns = []
    if exact:
        start, end = A, B
        prev_end = onset_b = None
    elif pause:
        k = next((k for k in range(len(segs) - 1) if segs[k][1] - 0.02 <= A <= segs[k + 1][0] + 0.02), None)
        if k is None:
            sys.exit(f"{name}: {C.fmt_t(A)} is not inside a silence; look with strip.py")
        prev_end, onset_b = segs[k][1], segs[k + 1][0]
        if onset_b - prev_end < a.pre + a.post + 0.2:
            sys.exit(f"{name}: the silence around {C.fmt_t(A)} is already short ({onset_b - prev_end:.2f} s)")
        start, end = prev_end + a.pre, onset_b - a.post
    else:
        # Cut start: the LONGEST silence between the last kept word and A (that is almost always the sentence boundary).
        # Whisper's A may be 0.3 s early or late; the window tolerates that.
        before = [w for w in W if w["s"] < A - 0.05]
        pe = before[-1]["e"] if before else A
        lo, hi = min(pe, A) - 0.5, A + 0.15
        gaps = [(segs[k][1], segs[k + 1][0]) for k in range(len(segs) - 1)
                if segs[k + 1][0] > lo and segs[k][1] < hi]
        if not gaps:
            sys.exit(f"{name}: no silence found around A ({C.fmt_t(A)}); look with strip.py, or give exact times with '!'")
        prev_end, onset_a = max(gaps, key=lambda g: g[1] - g[0])
        if abs(onset_a - A) > 0.4:
            warns.append(f"the chosen silence ends {onset_a - A:+.2f} s away from A: check the strip that the removed part starts at the right place")
        kb = seg_index_for(B - 0.02)
        if kb is None:
            sys.exit(f"{name}: no speech found after B ({C.fmt_t(B)})")
        onset_b = segs[kb][0]
        prev_end_b = segs[kb - 1][1] if kb > 0 else 0.0
        if onset_b <= onset_a + 0.01:
            # A and B are in the same silence: nothing to discard, this is a pause shortening
            half = max(0.0, (onset_b - prev_end - 0.2) / 2)
            pre, post = balance(half, half)
        else:
            # the far end of the silence on each side borders DISCARDED sound; usable up to GUARD, not just half
            pre, post = balance(room(onset_a - prev_end), room(onset_b - prev_end_b))
        start, end = prev_end + pre, onset_b - post
        if onset_b - B > 1.0:   # after a silence Whisper starts the next word 0.3-0.7 s early anyway; that is normal
            warns.append(f"the resumed speech starts {onset_b - B:.2f} s after B: check whether some sound is left in between")
        if B - onset_b > 0.25:
            warns.append(f"the resumed speech starts {B - onset_b:.2f} s before B: check that the cut end is in the right block")
    sf = round(start * fps)
    ef = round(end * fps)
    if not exact:
        if sf / fps < prev_end:
            sf = math.ceil(prev_end * fps)
        if ef / fps > onset_b:
            ef = math.floor(onset_b * fps)
    s_t, e_t = sf / fps, ef / fps
    if e_t - s_t < 0.2:
        sys.exit(f"{name}: cut too short or reversed ({C.fmt_t(s_t, 3)} -> {C.fmt_t(e_t, 3)}); check A/B")
    for t, label in ((s_t, "cut start"), (e_t, "cut end")):
        # same criterion as the speech blocks (>= 60 ms); a 40 ms click/breath is no reason to warn
        if any(s - 0.04 < t < e + 0.04 for s, e in segs):
            warns.append(f"{label} falls inside or too close to speech")
    kept_tail = [w for w in W if w["s"] < s_t - 0.05][-6:]
    removed = [w for w in W if s_t <= w["s"] < e_t]
    resumed = [w for w in W if w["s"] >= e_t - 0.3][:6]
    tag = "  (manual)" if exact else ("  (pause shortening)" if pause else "")
    print(f"[{name}] cut {C.fmt_t(s_t, 3)} -> {C.fmt_t(e_t, 3)}  ({e_t - s_t:.2f} s){tag}")
    print("     (word lists are APPROXIMATE, based on Whisper times; check the strips for accuracy)")
    print(f"     kept tail : ...{words_text(kept_tail)}")
    print(f"     removed   : {words_text(removed[:10])}{' ...' if len(removed) > 10 else ''}"
          f"  ({len(removed)} words in the transcript; words Whisper skipped do not show here)")
    print(f"     resumes   : {words_text(resumed)} ...")
    jb = s_t - max([e for s, e in segs if e <= s_t + 0.02], default=0.0)
    ja = min([s for s, e in segs if s >= e_t - 0.02], default=e_t + 9.9) - e_t
    print(f"     silence left at the join: {jb + ja:.2f} s ({jb:.2f} before + {ja:.2f} after)")
    if jb + ja < 0.7:
        warns.append("less than 0.7 s of silence left at the join (target ~1 s; a short gap can be fine inside a sentence)")
    print(f"     start strip {C.fmt_t(s_t - 1.5)}: {C.strip_line(env, s_t - 1.5, s_t + 0.7, {s_t: '['})}")
    print(f"     end strip   {C.fmt_t(e_t - 1.0)}: {C.strip_line(env, e_t - 1.0, e_t + 1.0, {e_t: ']'})}")
    for wmsg in warns:
        print(f"     WARNING: {wmsg}")
    warnings_total += len(warns)
    plan_cuts.append({"name": name, "start": s_t, "end": e_t, "start_frame": sf, "end_frame": ef,
                      "A": A, "B": B, "exact": exact, "pause": pause})

plan_cuts.sort(key=lambda c: c["start"])
for p, q in zip(plan_cuts, plan_cuts[1:]):
    if q["start"] < p["end"]:
        sys.exit(f"cuts overlap: {p['name']} and {q['name']}")
removed = sum(c["end"] - c["start"] for c in plan_cuts)
plan = {"video": meta["video"], "fps": fps, "duration": meta["duration"], "cuts": plan_cuts,
        "removed": removed, "expected_duration": meta["duration"] - removed}
out = a.out or os.path.join(work, "plan.json")
with open(out, "w", encoding="utf-8") as f:
    json.dump(plan, f, ensure_ascii=False, indent=1)
print(f"\nplan: {out}\ntotal removed {removed:.2f} s; {C.fmt_t(meta['duration'])} -> {C.fmt_t(plan['expected_duration'])}"
      f"; {warnings_total} warning(s)")
