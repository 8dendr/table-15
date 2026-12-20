"""Download the pinned MediaPipe Hand Landmarker model for local use."""

from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)
DIGEST = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
MODEL = Path(__file__).resolve().parents[1] / "model" / "hand.task"


def install(path=MODEL):
    if path.is_file() and sha256(path.read_bytes()).hexdigest() == DIGEST:
        return
    with urlopen(URL, timeout=30) as response:
        data = response.read(8 * 1024 * 1024)
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("Unexpected MediaPipe model digest")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    Path(tmp.name).replace(path)


if __name__ == "__main__":
    install()
    print(f"Hand model ready at {MODEL}")
