"""Download verified model and render dependencies without a package manager."""
import argparse
import base64
import hashlib
import io
from pathlib import Path
import tarfile
import urllib.request

from model import prepare

ROOT = Path(__file__).resolve().parents[1]
THREE = "https://registry.npmjs.org/three/-/three-0.187.0.tgz"
DIGEST = "Qiu7R+Cmh8CstZsY1uJOSWnVlfo7ZtNLV7mF8Jltk3LB3AtDu9cRZlcnRKkAk8Y4z6KKw35z7Y7Urd7jWY8etA=="
NEEDED = ("build/three.core.js", "build/three.module.js", "examples/jsm/loaders/STLLoader.js",
          "examples/jsm/controls/OrbitControls.js", "LICENSE")

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, help="Optional local SO-101 model directory")
    args = cli.parse_args()
    print("Verified", prepare(ROOT / "model", args.source))
    with urllib.request.urlopen(THREE, timeout=45) as response:
        data = response.read(32 * 1024**2)
    if hashlib.sha512(data).digest() != base64.b64decode(DIGEST):
        raise ValueError("Three.js integrity check failed")
    dest = ROOT / "vendor"
    dest.mkdir(exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for path in NEEDED:
            file = tar.extractfile("package/" + path)
            (dest / Path(path).name).write_bytes(file.read())
    print("Verified Three.js 0.187.0")

if __name__ == "__main__":
    main()
