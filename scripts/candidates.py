"""Step 2: finds stumble candidates and merges nearby ones into regions.

Signals:
  SILENCE        >= --gap s without speech, judged by the audio level (not by Whisper's timestamps)
  MISSED SPEECH  speech-level sound in a stretch with no words: Whisper may have skipped a mumble or a
                 half sentence -> listen with snippet.py
  RETAKE         a 3+ word phrase starts again within --window s AND there is a >= 1 s pause right before
                 the second take (the typical trace of a real restart)
  HIDDEN SPEECH  Whisper "stretched" a single word over several seconds and there is speech inside it:
                 abandoned attempts may be hidden in that word (example: a single "made" lasting 6.7 s)
Repetitions without a pause (natural in teaching: "the main idea ... the main idea") do not form regions;
they are listed at the end as "weak repetitions".
After the regions, two more lists (medium-size candidates):
  Adjacent repeats  1-3 words repeated back to back ("so the, so the", "in this, in this case")
  Long pauses       silences >= 1.6 s; those >= 2 s can be shortened in snap.py with "NAME@~T"

Usage: python candidates.py --work DIR [--gap 2.0] [--window 25] [--merge 8]
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--work", required=True)
ap.add_argument("--gap", type=float, default=2.0)
ap.add_argument("--window", type=float, default=25.0)
ap.add_argument("--merge", type=float, default=8.0)
a = ap.parse_args()

work = os.path.abspath(a.work)
meta = C.load_meta(work)
W = C.load_words(work)
env = C.envelope(C.load_wav(os.path.join(work, "audio.wav")))
segs = C.speech_segments(env)
norm = [re.sub(r"[^\w']", "", w["w"].lower()) for w in W]


def missed_speech(g0, g1):
    lo, hi = g0 + 0.15, g1 - 0.15
    return sum(max(0.0, min(e, hi) - max(s, lo)) for s, e in segs if e > lo and s < hi)


def pause_before(t):
    """How much silence precedes the speech block at t (judged by audio level)."""
    for k, (s, e) in enumerate(segs):
        if e > t - 0.02:
            prev_end = segs[k - 1][1] if k > 0 else 0.0
            return s - prev_end
    return 0.0


cands, weak = [], []
# 1) long silences by audio level
bounds = [(0.0, 0.0)] + segs + [(meta["duration"], meta["duration"])]
for (s1, e1), (s2, e2) in zip(bounds, bounds[1:]):
    if s2 - e1 >= a.gap:
        where = " (start of video)" if e1 == 0.0 else " (end of video)" if s2 == meta["duration"] else ""
        cands.append({"t0": e1, "t1": s2, "kind": "SILENCE", "size": s2 - e1, "note": f"{s2 - e1:.1f} s{where}"})
# 2) untranscribed sound between words
for i in range(len(W) - 1):
    g0, g1 = W[i]["e"], W[i + 1]["s"]
    if g1 - g0 >= 1.5:
        ms = missed_speech(g0, g1)
        if ms >= 0.8:
            cands.append({"t0": g0, "t1": g1, "kind": "MISSED SPEECH", "size": ms,
                          "note": f"{g1 - g0:.1f} s stretch without words holds ~{ms:.1f} s of sound (listen with snippet.py)"})
# 2b) hidden speech: a single word stretched over seconds, with speech inside
for w in W:
    d = w["e"] - w["s"]
    if d >= 1.2:
        speech = sum(max(0.0, min(e, w["e"]) - max(s, w["s"])) for s, e in segs if e > w["s"] and s < w["e"])
        hidden = speech - 0.6          # allowance for the word's own sound
        if hidden >= 0.6:
            cands.append({"t0": w["s"], "t1": w["e"], "kind": "HIDDEN SPEECH", "size": hidden,
                          "note": f"the word '{w['w'].strip()}' lasts {d:.1f} s with ~{speech:.1f} s of speech inside "
                                  f"(abandoned attempts may be hidden; listen with snippet.py)"})
# 3) repetitions
used = set()
for i in range(len(W) - 2):
    key = norm[i:i + 3]
    if "" in key or max(len(k) for k in key) < 4 or sum(len(k) for k in key) < 9:
        continue
    for j in range(i + 3, len(W) - 2):
        if W[j]["s"] - W[i]["s"] > a.window:
            break
        if norm[j:j + 3] != key:
            continue
        used.add((i, j))
        if (i - 1, j - 1) in used:          # continuation of the same repetition
            break
        n = 3
        while j + n < len(W) and i + n < j and norm[i + n] == norm[j + n]:
            n += 1
        phrase = " ".join(w["w"].strip() for w in W[j:j + n])
        # the match may start at the 2nd-3rd word of the sentence ("You can, you must..."): look a few words back too
        pb = max(pause_before(W[j - k]["s"]) for k in range(0, 3) if j - k > i + n - 1 or k == 0)
        item = {"t0": W[i]["s"], "t1": W[j]["s"], "size": W[j]["s"] - W[i]["s"],
                "note": f"'{phrase}' at {C.fmt_t(W[i]['s'])} and {C.fmt_t(W[j]['s'])}; {W[j]['s'] - W[i]['s']:.1f} s apart, "
                        f"{pb:.1f} s pause before the second"}
        if pb >= 1.0:
            item["kind"] = "RETAKE"
            cands.append(item)
        else:
            weak.append(item)
        break

# 4) merge into regions
cands.sort(key=lambda c: c["t0"])
regions = []
for c in cands:
    if regions and c["t0"] <= regions[-1]["t1"] + a.merge:
        r = regions[-1]
        r["t1"] = max(r["t1"], c["t1"])
        r["items"].append(c)
    else:
        regions.append({"t0": c["t0"], "t1": c["t1"], "items": [c]})
for r in regions:
    span = r["t1"] - r["t0"]
    strong = any(c["kind"] == "RETAKE" or (c["kind"] == "SILENCE" and c["size"] >= 4)
                 or (c["kind"] in ("MISSED SPEECH", "HIDDEN SPEECH") and c["size"] >= 1.5) for c in r["items"])
    r["big"] = span >= 5 and strong


def context(t0, t1):
    out, prev = [], None
    for w in W:
        if w["e"] < t0 or w["s"] > t1:
            prev = w
            continue
        if not out:
            out.append(f"[{C.fmt_t(w['s'], 1)}]")
        else:
            gap = w["s"] - prev["e"]
            if gap >= 0.8:
                ms = missed_speech(prev["e"], w["s"])
                extra = f" ~{ms:.1f}s sound" if ms >= 0.3 else ""
                out.append(f"<{gap:.1f}s{extra}> [{C.fmt_t(w['s'], 1)}]")
        out.append(w["w"].strip())
        prev = w
    return " ".join(out)


nbig = sum(r["big"] for r in regions)
print(f"video {C.fmt_t(meta['duration'])}, language {meta.get('language')}, {len(W)} words; "
      f"{len(regions)} candidate regions, {nbig} of them STRONG (= must inspect; grouping into big/medium by duration is your job)\n")
for k, r in enumerate(regions, 1):
    kinds = sorted({c["kind"] for c in r["items"]})
    tag = "STRONG" if r["big"] else "weak"
    print(f"=== REGION {k} [{tag}]: {C.fmt_t(r['t0'], 1)} - {C.fmt_t(r['t1'], 1)}  (~{r['t1'] - r['t0']:.1f} s)  [{', '.join(kinds)}]")
    for c in r["items"]:
        print(f"   - {c['kind']}: {c['note']}")
    print("   text: " + context(r["t0"] - 6, r["t1"] + 6) + "\n")

if weak:
    print("Weak repetitions (no pause; mostly natural speech, inspect only if they catch your eye in the text):")
    for w in weak:
        print(f"   - {w['note']}")

# 5) medium-size candidates: 1-3 words repeated back to back ("so the, so the", "in this, in this case").
#    Plain Whisper often swallows these repetitions; also listen to suspicious spots with snippet.py's
#    filler-prompted pass.
reps, i = [], 0
while i < len(W):
    hit = None
    for n in (3, 2, 1):
        a_, b_ = norm[i:i + n], norm[i + n:i + 2 * n]
        if len(b_) == n and a_ == b_ and "" not in a_ and not all(x.isdigit() for x in a_):
            hit = n
            break
    if hit:
        k = 2
        while norm[i + k * hit:i + (k + 1) * hit] == norm[i:i + hit]:
            k += 1
        first, second = W[i], W[i + hit]
        pb = pause_before(second["s"])
        phrase = " ".join(w["w"].strip() for w in W[i:i + hit])
        reps.append(f"{C.fmt_t(first['s'])}  '{phrase}' x{k}  ({pb:.1f} s of silence before the second"
                    f"{'; contiguous, a cut may clip a word' if pb < 0.15 else ''})")
        i += k * hit
    else:
        i += 1
if reps:
    print("\nAdjacent repeats (medium-size candidates; a cut needs silence between the takes):")
    for r in reps:
        print(f"   - {r}")

# 6) long pauses: those >= 2 s can be shortened to ~1 s in snap.py with "NAME@~T"
longp = [(e1, s2) for (s1, e1), (s2, e2) in zip(segs, segs[1:]) if s2 - e1 >= 1.6]
if longp:
    print("\nLong pauses (>= 1.6 s; those >= 2 s are candidates for shortening with ~, pauses at section/topic changes are natural):")
    for e1, s2 in longp:
        bef = " ".join(w["w"].strip() for w in W if w["s"] < e1)[-50:]
        aft = " ".join(w["w"].strip() for w in W if w["s"] >= s2 - 0.6)[:50]
        mark = "SHORTEN? " if s2 - e1 >= 2.0 else "         "
        print(f"   - {mark}{C.fmt_t(e1)} -> {C.fmt_t(s2)}  {s2 - e1:.1f} s | ...{bef} || {aft}...")
