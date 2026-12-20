"""Install only the four streaming recognizer assets from the pinned X-ASR release."""

import argparse
import hashlib
from pathlib import Path
import shutil
import tarfile
import tempfile
import urllib.request


ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "model"
BUNDLE = (
    "sherpa-onnx-x-asr-480ms-streaming-zipformer-transducer-zh-en-punct-int8-2026-06-05"
)
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{BUNDLE}.tar.bz2"
ARCHIVE_HASH = "fa5f63d618e5a01526e275a358bb7772e403f84808a4769fba52cffd8160bf74"
FILES = {
    "decoder.onnx": "a1cbc9eac2d5e3fb6617a218c67ad6daaa7f4e0fd225f08b2c22ab0413c8c257",
    "tokens.txt": "b818a60878b9aae978cbb8ad594acbd403d76d1af2e31ef4197c84e2dbdba27c",
    "encoder.int8.onnx": "908596dcc137a73b95be908ca55e88caa1b3dbbe8027c171615f4b0609c5eb1e",
    "joiner.int8.onnx": "aedb7fa697b2ab43f20499826fff7c997eea7d67db77be97769aeeeb726e63b3",
}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verified(folder):
    return all(
        (folder / name).is_file() and digest(folder / name) == expected
        for name, expected in FILES.items()
    )


def unpack(archive, folder):
    if digest(archive) != ARCHIVE_HASH:
        raise ValueError("X-ASR archive checksum mismatch")
    wanted = {f"{BUNDLE}/{name}": name for name in FILES}
    folder.mkdir()
    with tarfile.open(archive, "r|bz2") as bundle:
        for entry in bundle:
            if entry.isfile() and entry.name in wanted:
                name = wanted.pop(entry.name)
                with (
                    bundle.extractfile(entry) as src,
                    (folder / name).open("xb") as dst,
                ):
                    shutil.copyfileobj(src, dst)
    if not verified(folder):
        raise ValueError("Missing or damaged recognizer files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Use an existing .tar.bz2 file")
    args = parser.parse_args()
    if verified(MODEL):
        print("X-ASR model verified.")
        return
    if MODEL.exists():
        raise SystemExit(
            "Existing model is incomplete or modified. Move it aside before retrying."
        )
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".model-") as tmp:
        archive = args.archive
        if not archive:
            print("Downloading X-ASR model (134 MB)…")
            archive = Path(tmp) / "bundle.tar.bz2"
            with (
                urllib.request.urlopen(URL, timeout=90) as src,
                archive.open("xb") as dst,
            ):
                shutil.copyfileobj(src, dst)
        staged = Path(tmp) / "files"
        unpack(archive, staged)
        staged.rename(MODEL)
    print("X-ASR model installed and verified.")


if __name__ == "__main__":
    main()
