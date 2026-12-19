# stutter-cut

[![CI](https://github.com/burakadeveci/stutter-cut/actions/workflows/ci.yml/badge.svg)](https://github.com/burakadeveci/stutter-cut/actions/workflows/ci.yml)

*[Türkçe](README.tr.md)*

A [Claude Code](https://claude.com/claude-code) skill that removes stutters, retakes, repeated sentences and dead air from lecture and screen recordings, so you don't have to scrub through the timeline yourself.

You say:

> Remove the stutters and long pauses from `D:\Lectures\week-07.mp4`

and Claude:

1. **transcribes** the speech locally with [faster-whisper](https://github.com/SYSTRAN/faster-whisper), with word timestamps. The audio never leaves your computer.
2. **finds candidates:** sentences started over, abandoned attempts, mumbles Whisper skipped, words that hide several takes, back-to-back repeats and long pauses.
3. **listens again** to every unclear stretch on its own, so it never cuts something it hasn't identified.
4. **places each cut inside real silence** by reading the audio energy at 20 ms resolution. Whisper's timestamps drift by 0.3–0.7 s, which is enough to clip a word.
5. **shows you the list** (what goes, what stays, where the screen will jump, the new duration) and waits for your OK.
6. **cuts with ffmpeg** into a new file (`<name>_cut.mp4`; the original is never touched) and **verifies every join**: duration, audio/video sync, clipped words, the silence left at each join, and frames.

The scripts measure, Claude judges, and you approve. Deciding whether a repeated phrase is a stumble or deliberate emphasis needs judgment, which is why this is a skill and not just a script.

## Requirements

- [Claude Code](https://claude.com/claude-code)
- Python 3.10+
- `pip install -r requirements.txt` (faster-whisper, imageio-ffmpeg, numpy). imageio-ffmpeg ships its own ffmpeg with libx264, so you don't need a system ffmpeg.
- About **5 GB of free RAM** while transcribing, and ~1.5 GB of disk for the Whisper *medium* model (downloaded once from Hugging Face on first use).
- A GPU is not needed. On a mid-range laptop CPU, a 16-minute lecture transcribes in about 7–11 minutes, and encoding runs at ~2.5× real time.

## Install

Clone the repository into your Claude Code skills folder:

```bash
# macOS / Linux
git clone https://github.com/burakadeveci/stutter-cut.git ~/.claude/skills/stutter-cut
cd ~/.claude/skills/stutter-cut
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

On macOS and Linux the packages go into a virtual environment (`.venv`) inside the skill folder, because most Linux distributions and Homebrew's Python refuse a plain `pip install` (`externally-managed-environment`). The skill uses that environment when it is there.

```powershell
# Windows (PowerShell)
git clone https://github.com/burakadeveci/stutter-cut.git "$env:USERPROFILE\.claude\skills\stutter-cut"
python -m pip install -r "$env:USERPROFILE\.claude\skills\stutter-cut\requirements.txt"
```

Start a new Claude Code session; the skill is picked up automatically.

## Use

Just ask, in any language:

- "Clean up my lecture video `C:\Videos\week3.mp4`. Cut the big stumbles and the long pauses."
- "There's a restart around 2:00–2:30 in `talk.mkv`, find the others like it."
- "Videodaki takılmaları ve tekrarları kes: `Ders-08.mp4`"

What you get:

- `<name>_cut.mp4` next to the original. Later rounds are written as `_cut_v2.mp4`, `_cut_v3.mp4`, …
- A report listing the time of every join in the new video, so you can listen to those spots.
- If you come back with "there's still a stumble at 5:10", Claude converts that time back to the original and re-cuts from the original, never from the already-cut file.

Defaults (change them by just saying so):

- big and medium stumbles are cut, small ones are left;
- hard cuts with no transitions;
- about 1 s of silence at each join.

## Scripts

They can also be run by hand. They all take the work folder that `transcribe.py` prints.

| Script | What it does |
|---|---|
| `check_env.py` | Checks ffmpeg (+libx264), faster-whisper and the model cache |
| `transcribe.py` | Extracts the audio, detects the language (5-window vote), transcribes in resumable chunks |
| `candidates.py` | Lists stumble candidates: retakes, silences, missed and hidden speech, adjacent repeats, long pauses |
| `snippet.py` | Re-transcribes short ranges on their own (plain + filler-prompted pass) |
| `strip.py` | Shows word times and a 20 ms audio-energy strip for a range |
| `snap.py` | Places cuts inside silences, aligns them to frames, writes `plan.json` |
| `framediff.py` | Tells whether the screen changes across each cut (scroll, slide) |
| `cut.py` | Encodes the new file (H.264 CRF 20, 10 ms audio fade at joins) |
| `verify.py` | Checks duration, sync, each join's audio and silence, and builds a frame sheet |
| `map_time.py` | Converts times in a cut version back to the original |

## Status and limits

- **Tested on:** four English-language screen-recorded lectures (OBS, 1080p60, webcam box in a corner, 15–28 minutes each) on Windows 11.
- **Smoke-tested on Linux** (CachyOS, Python 3.14): every script was run from transcription to verification on short generated clips (10, 25 and 29.97 fps; `.mkv` and `.mp4`). No real lecture has been cut there yet.
- **Checked automatically:** on every push, CI installs the requirements and runs a smoke test without the speech model (`tests/smoke.py`) on Windows, macOS and Linux, with Python 3.10 and 3.14.
- **Not tested yet:**
  - Other spoken languages. Filler prompts exist for 16 languages, and the language detection and the rest of the pipeline are language-independent, but none of them has been run on a real recording yet.
  - macOS with the speech model. Only the model-free smoke test has run there.
  - Several speakers, music under the speech, noisy rooms without a noise gate.
- **Languages written without spaces** (Japanese, Chinese, Thai): repeated-phrase detection is unreliable; silences and hidden speech still work.
- **Re-encoding:** the output is re-encoded so cuts land on exact frames. It is roughly the size of the original.
- **One audio track:** only the first audio track goes into the output. Extra audio tracks, subtitles and chapters are dropped.

Issues and pull requests are welcome, especially reports from other languages; see [CONTRIBUTING.md](CONTRIBUTING.md).

## Privacy

Speech recognition runs entirely on your machine. The only network access is the one-time model download from Hugging Face (telemetry disabled). Claude sees the transcript text, timings and a few frames, the same as anything else you work on in Claude Code.

## License

[MIT](LICENSE)
