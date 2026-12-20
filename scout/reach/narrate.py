"""Local macOS narration for text produced by the tray planner."""
from functools import lru_cache
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory


@lru_cache(maxsize=32)
def wave(message):
    # The HTTP handler accepts only complete, previously generated responses.
    with TemporaryDirectory() as folder:
        destination = Path(folder) / "response.wav"
        run(["/usr/bin/say", "-o", str(destination), "--file-format=WAVE",
             "--data-format=LEI16@22050", "-f", "-"], input=message.encode(),
            capture_output=True, check=True, timeout=8)
        return destination.read_bytes()
