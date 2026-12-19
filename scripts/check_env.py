"""Environment check: ffmpeg (+libx264), faster-whisper, model cache. Says what to install if something is missing."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

ok = True
print("python:", sys.version.split()[0])
ff = C.find_ffmpeg()
print("ffmpeg:", ff)
enc = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True, errors="replace").stdout
if "libx264" not in enc:
    ok = False
    print("  ! this ffmpeg has no libx264 -> python -m pip install imageio-ffmpeg (its ffmpeg includes libx264)")
try:
    import faster_whisper
    print("faster-whisper:", faster_whisper.__version__)
except ImportError:
    ok = False
    print("  ! faster-whisper missing -> after asking the user: python -m pip install faster-whisper")
try:
    import av
    print("av (PyAV):", av.__version__, "(the scripts read the audio themselves; a PyAV version mismatch does not matter)")
except ImportError:
    pass
hub = os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub")
prefix = "models--Systran--faster-whisper-"
models = [d[len(prefix):] for d in os.listdir(hub) if d.startswith(prefix)] if os.path.isdir(hub) else []
print("downloaded Whisper models:", ", ".join(models) or "none (the first run downloads medium, ~1.5 GB)")
print("RESULT:", "READY" if ok else "MISSING")
sys.exit(0 if ok else 1)
