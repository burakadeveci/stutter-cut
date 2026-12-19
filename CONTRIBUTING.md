# Contributing

Issues and pull requests are welcome. The most useful thing right now is a report from a real recording in a language other than English, or from macOS or Linux; the issue form "Language or platform report" asks for what is needed.

Never put a recording, or audio or frames taken from one, in an issue or a pull request. Script output and a few transcript lines are enough.

## Adding or improving a language

Filler prompts live in `PROMPTS` in `scripts/common.py`. A prompt must be written in the spoken language itself: a prompt in another language pulls Whisper towards that language. A good prompt has

- the fillers speakers of that language really use,
- a one- or two-word repetition,
- a natural "let me say that again" phrase.

If you speak the language, say so in the pull request, and if you can, try the prompt on a recording with `snippet.py` first.

## Checking a change

Before you open a pull request:

1. `python scripts/check_env.py`
2. `python tests/smoke.py`. It generates a short clip and runs every script that does not need the speech model; CI runs the same test on Windows, macOS and Linux.
3. If you touched `transcribe.py`, `snippet.py` or `verify.py`, run them on a short real clip; the smoke test does not cover them. `transcribe.py --model base` is fast enough for a check, and the later scripts use the model recorded in the work folder.

Say in the pull request what you ran and on which system.

## Conventions

- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/) (`fix(cut): ...`, `docs: ...`).
- `README.md` and `README.tr.md` say the same thing; change both.
- `SKILL.md` is what Claude reads. Keep its `description` within 1024 characters and the file under 500 lines, and keep advice that came out of real use tied to the case that produced it.
- The scripts print plain text for Claude to read. Keep the words `WARNING`, `PROBLEM`, `NARROW` and `SHORT GAP` stable; `SKILL.md` refers to them.
