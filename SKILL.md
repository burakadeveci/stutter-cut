---
name: stutter-cut
description: >-
  Finds and cuts stutters, repeated sentences, abandoned-and-restarted takes and long dead air in lecture
  recordings, screen recordings, presentations, tutorials or any talking-head video, and writes a new file
  without touching the original. Transcribes locally with faster-whisper (the audio never leaves the
  machine), places every cut inside real silence by reading the audio energy, cuts with ffmpeg and
  verifies every join. Works in any spoken language.
  Use this skill whenever the user wants stumbles, retakes, repetitions, "uh/um" stretches or long pauses
  removed from a .mp4/.mkv/.mov recording, e.g. "remove the stutters / repeated takes / dead air from my
  recording", "clean up my lecture video", "there's a stumble at 2:00-2:30", "I need to cut this in CapCut",
  or in Turkish "videodaki takılmaları / tekrarları / boşlukları kes", "ders videomu temizle", "şu kayıtta
  2:00-2:30 arası takılma var". Use it even when CapCut, Premiere or another editor is mentioned: those apps
  can't be driven from here.
---

# stutter-cut: remove stutters, retakes and dead air from talking videos

You cannot watch or listen to the video. You work from three things instead:
- a word-timed transcript of the speech,
- the audio level at 20 ms resolution,
- frames from the screen.

Two rules carry the whole workflow:
- **Nothing is cut before the user approves the list** (unless they explicitly waive that, see step 5). Which stumble goes is the user's call; a wrong cut loses information.
- **Every cut point is checked against the audio.** Whisper's word times can drift 0.3–0.7 s. In the first real run, 4 of 8 cuts placed from Whisper times alone would have clipped a word; the energy strip caught it.

Talk to the user in their own language and keep it friendly. If you use a technical term, explain it in one sentence.

## Default editing preferences

These came out of real use. Follow them unless the user says otherwise, and remember what a user tells you.
- **Cut big and medium stumbles**, not only the big ones (sizes in step 2). Leave small ones alone.
- **Hard cuts, no visual transitions.**
- **Leave ~1 s of silence at every join.** Joins with ~0.5 s felt "too sharp", like jump cuts.
- **Don't let joins pile up.** Don't cut a lone filler or pause that saves less than ~2 s. If fixing a messy passage would take two or more cuts within a few seconds, offer to remove the whole passage instead (step 9, item 3).
- **Never leave a stumble right next to a join.** A stumble on its own is a small blemish. With a camera jump right before or after it, it looks like a fix that failed (step 2).

## Start rule: pin down the spoken language

The skill works in any language; Whisper medium is multilingual. But a wrong language breaks everything: Whisper then "translates" or invents text, and the word times and the candidate list become meaningless. In one test, an English lecture was detected as Turkish (85%) from its first seconds, and from the first minute on Whisper produced invented Turkish. So start every job like this:

1. **Give the language up front.** If the user said it, or the course name, file name or on-screen text makes it obvious, pass `--lang <code>` (e.g. an English-language course → `--lang en`).
2. **If the language is unclear**, let auto-detection run, but check its output.
   - `transcribe.py` samples 30 s at 5 places spread over the video and sums the language probabilities.
   - It prints `WARNING` if the windows disagree or the average is under 90%.
   - On a WARNING, or if the first lines look like nonsense, stop and restart with `--lang`. Ask the user if needed.
   - Detection can still be weak (accents, mixed-language terms, noisy audio). On the lecture above, the 5-window vote found the right language (`en`), but only at 57%; 3 of the 5 windows said `tr`. A majority vote would have been wrong; summing probabilities saved it. So the real protection is item 1: if you know the language, give it.
3. **Two languages are in play.** Talk to the user in their language. Quote the words in the video in the video's language, verbatim.
4. **Fillers depend on the language:**

   | Language | Fillers |
   |---|---|
   | en | uh, um |
   | tr | ııı, şey, yani |
   | de | äh, ähm |
   | fr | euh |
   | es | eh, este |
   | ar | يعني |

   `PROMPTS` in `common.py` holds a filler prompt written in each of ~16 languages. For those, snippet.py makes two passes (plain + filler-prompted). For a language that is not listed, **no** prompt in another language is used, because it would pull Whisper towards that language; snippet.py makes a single pass and catches fewer fillers. Then rely more on the energy strip and HIDDEN SPEECH signals, or add a line to `PROMPTS` in that language: its real fillers, a one- or two-word repetition, and a "let me say that again" phrase.
5. **Languages written without spaces** (Japanese, Chinese, Thai): Whisper returns syllables or character pieces instead of words. The repetition counter (RETAKE, adjacent repeats) is unreliable there; work with silences, hidden speech and snippets.
6. **Language-independent:** the duration thresholds, the energy strip, cutting and verification work the same in every language.

## Tools

The scripts live in `scripts/`; run each as `python <skill-folder>/scripts/<script>.py ...` (`python3` on macOS/Linux).
- **Which Python:** if `<skill-folder>/.venv` exists, the packages are in there; run every script with `<skill-folder>/.venv/bin/python` (on Windows `<skill-folder>\.venv\Scripts\python.exe`) instead of `python`.
- **ffmpeg:** the exe bundled with the `imageio-ffmpeg` package. There may be no ffmpeg on PATH; if you run ffmpeg by hand, use the path `check_env.py` prints.
- **Speech recognition:** `faster-whisper` (medium model, CPU, int8). The model (~1.5 GB) downloads on first use; after that everything runs locally.
- **Keep the installs.** They are needed for the next video; don't uninstall them when the job is done.
- **Rough timings on a mid-range laptop CPU:**
  - 16 minutes of audio transcribes in 7–11 minutes.
  - `snippet.py` reloads the model on every call (~15 s); pass all ranges in **one call**.
  - 1080p60 encoding runs at 2.3–2.9× real time; a 14-minute output takes ~5–6 minutes.
  - `verify.py` takes a few minutes; it transcribes ~10 s around every join.
- **Run long commands** (`transcribe.py`, `cut.py`) in the background. Progress goes to the output; the transcript is also written line by line to `transcript.txt` in the work folder.
- **Memory:** Whisper allocates ~5 GB. On a machine short of memory (browsers, cloud sync), one transcription was killed by the system and another, swapping to disk, managed only 4 minutes of audio in 84 minutes. Hence:
  - `transcribe.py` transcribes in ~5-minute chunks split at silences and saves each to `parts/`. If it stops, **run the same command again**; finished chunks are skipped.
  - If it seems slow, compare the Python process's working set with its private memory: a working set far below the allocation means it is swapping. Check its CPU time too.
  - Never run two Whisper jobs (`transcribe`/`snippet`/`verify`), or a Whisper job and an encode, at the same time.

## Workflow

### 0. Environment
Run `check_env.py`.
- If something is missing, tell the user what would be installed and install it **only after they agree** (`python -m pip install -r <skill-folder>/requirements.txt`).
- If pip refuses with `externally-managed-environment` or there is no pip at all (most Linux distributions, Homebrew's Python on macOS), don't force it with `--break-system-packages`. Make a virtual environment in the skill folder and install there: `python3 -m venv <skill-folder>/.venv`, then `<skill-folder>/.venv/bin/python -m pip install -r <skill-folder>/requirements.txt`. From then on use that Python (see Tools).
- If they ask about privacy: the audio never leaves the computer; only the model is downloaded once from Hugging Face.

### 1. Transcribe (background)
```
python scripts/transcribe.py "<video>" [--work <dir>] [--lang <code>]
```
- The work folder defaults to `stutter-cut/<video name>` in the system temp folder (`%TEMP%` on Windows); the script prints the path first. Don't fill the user's folders with working files; put your own intermediate files (frames, logs) in the work folder too.
- Follow the **start rule** above for the language. Always look at the `language:` line and the first few lines of output.
- Whisper tends to clean up fillers ("er, um") and repetitions. The script gives it a prompt that reduces this but doesn't prevent it; that is why step 3 exists.

While you wait, get to know the video. Grab frames from a few places and see what kind of recording it is: a screen recording? A camera box in a corner? Is the page scrolled? For a 4x4 sheet of 16 frames, `-t 48` matches `fps=1/3`:
```
"<ffmpeg path>" -ss 120 -t 48 -i "<video>" -vf "fps=1/3,scale=640:-1,tile=4x4" -frames:v 1 "<work folder>/frames.png"
```
If the user gave an example ("a stumble at 1:10–1:40"), that spot is a known stumble. Calibrate what you find against it.

### 2. Extract candidates
```
python scripts/candidates.py --work <dir>
```
Nearby candidates merge into regions. Each region is tagged `STRONG` or `weak`. STRONG means "must inspect": it lasts at least 5 s and carries a strong signal such as a retake, a long silence or hidden speech. You do the big/medium grouping by duration, using the table below. Signals:
- **SILENCE:** ≥2 s without speech, judged by the audio level.
- **MISSED SPEECH:** speech-level sound in a stretch where no words appear. Whisper may have skipped a mumble or a half sentence.
- **HIDDEN SPEECH:** Whisper stretched a single word over seconds and there is speech in that time. Abandoned attempts may be hidden inside that word; a single "made" lasting 6.7 s once hid two restarts. Don't call this spot "clean" from the full transcript.
- **RETAKE:** a phrase of 3+ words starts again within 25 s **and** there is a ≥1 s pause right before the second take.
- **Weak repetitions:** the list after the regions; repetitions with no pause. Most are natural in teaching ("the main idea … the main idea").
- **Adjacent repeats:** 1–3 words repeated back to back (*"so the, so the"*, *"in this, in this case"*). These are medium candidates. Those marked "contiguous" have no silence between the takes, so a cut may clip a word. Plain Whisper swallows most of these; also listen to suspicious spots with the snippet's filler-prompted pass.
- **Long pauses:** every silence ≥1.6 s with its context. Those ≥2 s are marked `SHORTEN?`. A pause at a section or topic change (e.g. before *"In conclusion"*) is natural; leave it.

Also read `transcript.txt` from start to end, for two reasons:
- Some retakes are rephrased rather than repeated word for word (e.g. *"There are three types of…"* → *"There are three … main groups…"*). The counter can miss them.
- If the text between two takes of a RETAKE candidate talks about something else (e.g. "In this graph we can see…" said twice for two different graphs), it is content, not a stumble.

**Grouping.** Users think in durations. Propose cutting the big and the medium ones (see the default preferences).

| Group | Typical examples | What to do |
|---|---|---|
| **Big** (~10 s and up) | Restarting a sentence, an attempt abandoned halfway, long dead air | Cut |
| **Medium** (~2–10 s) | The list below | Cut (show in the list) |
| **Small** (under ~1.5 s) | A single "uh", one word said twice, a natural breath | Leave; just count them |

Medium stumbles look like this:
- Short retakes.
- Phrases repeated back to back: *"it is, it is the main reason"*, *"and these, and these results"*, *"so before, … before the test"*.
- Restarting after an "uh/umm": *"we'll look at the, we'll look at it"*, *"what do, what does, what do they show"*.
- A pause of 2 s or more in the middle of an explanation. Shorten it to ~1 s with `~` (step 4).
- A doubled closing: *"…for today, thanks. Thanks for watching."* Drop the first.

**Never leave a stumble next to a join.** A stumble on its own is a small blemish. When a camera jump comes right before or after it, the viewer reads it as "someone tried to fix this and failed". When you plan each join, read ±5 s around it and look for leftover stumbles (a repeat, a half word, "uh, was"). There are three ways out:
1. Widen the cut so it swallows that stumble too.
2. Clean the stumble with a separate cut.
3. If neither works because the words touch, reconsider whether that join is worth it.

Two invented examples of what goes wrong:
- **A messy re-explanation:** *"the sample size was 120, so this, uh, small n, uh, lower, lowercase n is, uh, refers to the, uh, participants. [4 s] And the sample size was 120 participants."* Shortening only the 4 s pause is wrong. The right cut drops the messy explanation and the first statement as a whole and keeps the clean second one. An explanation that says the same thing twice is a retake, even when the words differ.
- **Small stumbles in a row:** *"the effect of, the effect on blood pressure was, uh, was about twelve-, twelve percent"*. Cutting only *"was, uh,"* from the middle leaves the other two stumbles on either side of the new join.

**If a whole first take is said again later, make one cut.** Suppose you plan two cuts: a 12 s silence, and 10 s later *"and they also, uh"*. But the whole section in between (*"In the methods part, they describe … the sample size"*) is explained again in the second take 30 s later. Cut that way, the video would contain the same sentence twice, with two joins. The right cut runs from the start of the first take to the start of the second. When two cuts are close together, compare the text between them with the text that follows.

A medium stumble can only be cut if there is silence on both sides of the part to drop. If the words touch (e.g. *"the-the-the"* with no silence in between), the cut would clip a word; count it as small and leave it.

Digressions, explanations and examples are content; don't cut them, even when they are off-script. If the user said "there are 4–5 of them", keep the big group close to that number.

### 3. Clarify suspicious spots
Pass every MISSED SPEECH, HIDDEN SPEECH and unclear stretch in **one call**:
```
python scripts/snippet.py --work <dir> 1:05.5-1:19 3:29.5-3:40 5:41-5:53
```
Each clip is transcribed on its own, twice: plain and filler-prompted. A stretch that looks empty in the full transcript often turns out to be a half sentence here.

The filler-prompted pass sometimes **invents** things: it may write "okay" over silence or write a word twice. So:
- Trust what both passes agree on.
- Accept something seen in only one pass only if the strip shows real sound at that moment.

**Don't put a stretch whose content you haven't identified on the cut list.** That gap may be a real sentence Whisper skipped.

**Listen to long HIDDEN SPEECH words in short windows, even inside `weak` regions.** A long snippet window still swallows repetitions. In one case a 28 s window wrote *"12 percent"*, while 2 s windows split at the strip's silences revealed what was really said: *"was, uh, was about twelve-, twelve percent"*. The region had been passed over as `weak`, and the user caught it while watching. Method:
- Split the range of any word lasting over 1.5 s into speech blocks using the strip.
- Pass each block, or each pair of blocks, as its own snippet range.

**If you are cutting a pause in the middle of a sentence**, snippet the short pieces on **each side** of the pause **separately** (e.g. `2:10.2-2:11.3 2:18.4-2:19.6`). After a pause, speakers often repeat their last few words (*"and this… [7 s] and this shows…"*). The full transcript, and a single snippet covering both sides, swallow that repetition. After the cut it is heard as a stutter: *"and this, and this"*. If there is a repetition, move the cut start to the silence before the first take. (Once this was only caught by `verify.py`, and the video had to be encoded again.)

To see word times and the audio strip:
```
python scripts/strip.py --work <dir> 7:25.8-7:28.8
```
Each strip character is 20 ms:

| Character | Meaning |
|---|---|
| `#` | speech (> -35 dB) |
| `+` | -35…-45 dB |
| `-` | breath or weak sound |
| `.` | silence |
| `\|` | 0.5 s mark |

Recordings from OBS and similar tools often have a noise gate, so silence is digital zero and the strip reads very cleanly.

### 4. Place the cut points
Define each cut as `NAME@A-B`:
- **A:** the start of the **first** word to discard.
- **B:** the start of the first word to **keep** after the cut, i.e. the clean take.

By default the **last, clean take stays** and the earlier ones go. Whisper or snippet times are good enough as a starting point for A/B.
```
python scripts/snap.py --work <dir> "1@1:12.40-1:31.05" "2@4:03.6-4:14.3" "3@!5:27.55-5:47.53" "4@~9:58.9"
```
The script finds the speech blocks A and B belong to from the audio:
- It puts the cut start in the **longest silence** between the last kept word and A (~0.5 s after the speech ends).
- It puts the cut end ~0.5 s before the measured start of the resumed speech.
- It aligns both to video frames and writes `plan.json`.

That leaves **~1 s of silence** at every join, which sounds like a natural sentence break and softens the jump of a camera box.
- If one side's silence is short, the script takes what it can without getting closer than 0.12 s to discarded sound, and makes up the rest from the other side.
- Each cut prints a `silence left at the join` line; under 0.7 s gives a WARNING.
- Take that warning seriously at sentence boundaries. For small fixes inside a sentence (*"and ‖ we see the result"*), 0.3–0.6 s is natural.

**Pause shortening:** `"NAME@~T"` keeps 0.5 s at each end of the silence containing moment T and drops the middle. It brings long pauses down to ~1 s without dropping words. Use it only for pauses of ~2 s and more; for shorter ones there is nothing to gain, only a jump to add.

For each cut it prints two strips (`[` cut start, `]` cut end). The kept/removed/resumes word lists in the same output are **approximate**, based on Whisper times; trust the strips. **Check every strip:**
- `[` must sit in silence **after the end** of the kept speech.
- `]` must sit in silence **right before** the resumed speech.

On a WARNING, read where speech really starts from the strip with `strip.py`. Then fix A/B and run again, or give exact times by hand with `!` (like the 3rd example above; only aligned to frames).

Then the screen check:
```
python scripts/framediff.py --work <dir> [--exclude 0,0.67,0.17,1]
```
Is the screen the same at the start and end of each cut, or has the page changed (scrolling, a slide)? `--exclude` leaves a camera box in a corner out of the comparison (fractions x0,y0,x1,y1). If the page changes, a hard cut makes the screen jump; tell the user.

### 5. Present the list, get approval
Use this layout (in the user's language):

```
## Big stumbles (N, ~X s in total)
| # | Range to cut | What goes | What stays |
|---|---|---|---|
| 1 | **1:12 → 1:31** (~19 s) | The sentence starts 3 times: *"..."* | The last, clean take: *"..."* |

## Medium (also to be cut)
...
```
After the table:
- Say briefly what you checked: that you listened to skipped sounds one by one, and whether the screen stays the same or changes.
- Count the small stumbles you deliberately left alone.
- If fixing a passage would take 2 or more cuts within a few seconds, offer two options: fix it with small cuts, or remove the passage as a whole (see step 9, item 3).
- Give the new duration (old → new).

Then ask plainly: which ones should I cut, and do you want soft transitions where the page jumps? The default is **hard cuts, no transitions**. Don't go on to step 6 before you have an answer.

**If the user says "no need to approve, just find and cut"**, cut without presenting the list first. That permission covers the video it was given for, not the next one. In that case:
- Decide by the default preferences above and by what this user has told you before.
- Before cutting, listen separately to the **first kept word** at doubtful joins: start the snippet at the cut end.
- The list goes to the user in the final report: each cut's range in the original, what was dropped, any content lost, where the page jumps, which joins to listen to, and what you deliberately left.

### 6. Cut (background)
```
python scripts/cut.py --work <dir> [--only 1,2,5]
```
- **Output:** `<name>_cut.mp4` in the video's folder. It never touches the original and never overwrites an existing file. If the output already exists, ask the user or give another name with `--out`.
- **In a feedback round** (the user watched the first output and came back), don't delete the old output. The user may still have it open, and their times refer to it. Write the new one with `--out <name>_cut_v2.mp4` and ask whether to delete the old one.
- **If the user's times refer to the cut video**, convert them to the original with `map_time.py` (step 9). Always re-cut from the original; never encode the cut file again.
- **Encoding:** the video is re-encoded with H.264 CRF 20, so cuts land exactly on frames and audio and video never drift. The file is roughly the size of the original; a little bigger per minute than an OBS recording. For a smaller file, `--crf 23`.
- **Joins:** each join gets a 10 ms audio fade. It prevents clicks and is inaudible; it is not a visual transition.
- **Only the first audio track is kept.** Extra audio tracks (e.g. an OBS recording with separate microphone and desktop tracks), subtitles and chapters are not copied to the output. If the source has them, tell the user before cutting.
- **If it stops halfway:** the `-n` flag blocks a retry. Delete the partial output you produced and run again.

### 7. Verify
```
python scripts/verify.py --work <dir>
```
- **Duration and streams:** is the duration as expected, are audio and video the same length?
- **Joins:** the audio **before and after** each join is transcribed **separately**. Each should read "…end of the previous sentence. ‖ clean take…". Transcribed in one window, Whisper may write the next sentence's first word before the join, which looks like a clipped word. Separate windows tell a real clip from that illusion.
- **Strip:** `^` marks the join. Speech closer than 0.12 s to the join gives a **NARROW** warning. Either fix a NARROW join or tell the user in the report to listen to it.
- **Gap:** the total silence at each join is printed. Under 0.7 s is a **SHORT GAP** warning; such joins felt "too sharp". Fix it at a sentence boundary; inside a sentence, for a small fix, it can be acceptable.
- **Text:** the BEFORE/AFTER texts come from Whisper without a prompt and mishear words. **Don't pass them on** to the user; use them only to decide whether a word was clipped. When you quote in the report, use the clean version from the transcript or a snippet.
- **Frames:** look at `joins.png` with Read. There must be no black or broken frames, and page jumps should be where you expected them.

If a join is broken, fix that cut with `snap.py`, delete the partial output and cut again. Don't say "done" before these checks pass.

### 8. Report
Tell the user:
- The full path and size of the output file.
- Old and new duration, and how many seconds were removed.
- The time of every join **in the new video**, so they can listen there. You can't hear the audio, so you should suggest this.
- Where the page jumps.
- Anything you did differently from the list, e.g. if you also took the silence next to a cut.

### 9. Feedback round
The user may watch the output and come back with "there's another stumble here" or "this join is too sharp". In such a round:

1. **Convert the times.** The user's times refer to the **cut video they watched**. Don't add things up in your head; doing it by hand has been off by 20 s. Use the script:
   ```
   python scripts/map_time.py --work <dir> [--record <name>_cut_v2] 0:43 1:36 11:00
   ```
   Using the `cut_record_<output name>.json` that `cut.py` keeps for each version, it gives the original time and the nearest join. A spot the user calls "around 1:36" is often a few seconds from a join. Look at ±10 s around that time in the original.
2. **Re-plan on the original.** Pass all old and new cuts in a single `snap.py` call. Don't cut the cut file again; that costs another round of quality.
3. **Consider removing a messy passage whole instead of patching it.** If a passage only comes right with 2 or more small cuts within a few seconds, it still sounds choppy, and the camera box jumps several times in a row. Invented example: *"This connector must come at the start of the sentence, and, and it, uh, and it links… it links two, two different clauses"*, patched with 2 cuts into *"…of the sentence. ‖ And it links ‖ two different clauses"*. A user may well say "just remove all of it". If the surroundings flow without the passage, offer removing it whole as an option from the start. Fewer than ~3 s between two joins is a warning sign.
4. **Scan around the spot the user pointed at.** If the user noticed one stumble, the same sentence may hold others, and a join may be close by. Listen again to a few seconds around it in short snippet windows, then solve it all together: one cut, or the whole passage? User times are approximate: a repeat reported "in the second or two before 11:45" may be there, while the start of the same sentence holds another one 8 s earlier.
5. **Write the new output under a new name** (`_v2`, `_v3`…). Delete the old one when the user says so.
6. **Final version.** Users often give the final version a proper name (e.g. `08-Topic.mp4`). Rename it as asked; don't delete intermediate versions without asking.

When the job is done, don't start the next video on your own. A user saying "then move on to the next one" may mean "skip it" rather than "process it"; if it is unclear, ask.

## Troubleshooting
- **`open() got an unexpected keyword argument 'metadata_errors'`:** a PyAV version mismatch. The scripts read the audio themselves and pass an array to the model, so they are not affected; in your own code, pass a numpy array instead of a file path.
- **The model download takes long:** progress can be seen under `~/.cache/huggingface/xet/logs`. Symlink warnings are harmless.
- **A cut falls inside a word:** the Whisper time may point at the wrong block. Look at that range with `strip.py` and fix A/B, or give the exact time by hand with `!`.
- **Python module clash:** when you run `python -c` or short scripts of your own, a file named like a standard module (`inspect.py`, `json.py`) in the current folder stops even `numpy` from loading. Don't give your own helper scripts such names. The skill's scripts are not affected.
