#!/usr/bin/env python3
"""Prepare the pinned SO-101 TPU finger / wrist camera model locally.

Run from the twin directory. With --source no network access is attempted.
Keep the resulting model directory local. See SOFT_GRIPPER_NOTICE.txt.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import urllib.request


# Data from Hebbian-Robotics/rua@dd2df95945eaeb27dae4c5b1d231ad92a52e6ee8
# robots/so101/assets.toml, restricted to this assembly and its notices.
REVISION = "cebc667f5c8df182d08f248ce0760b8e4e2e71a0"
URL = f"https://raw.githubusercontent.com/Hebbian-Robotics/so101/{REVISION}/setup/assets/robot/so101/"
URDF = "robot-soft-gripper-camera.urdf"
CHECKSUMS = {
    "LICENSE.txt": "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4",
    "SOFT_GRIPPER_NOTICE.txt": "a1054887fdaf4dc123269c3f49753766a4dbbc762bc7f4cf55420c8ce2e13417",
    "base_motor_holder_so101_v1.stl": "2b868734361acd1ea0781dadf200e1cb339c9572b28d9cf6e56385cf4f9e006d",
    "base_so101_v2.stl": "4e303f0474673d7d491a39a674e53e3eeea5ed2db1c86974f681fefe009ca5f2",
    "motor_holder_so101_base_v1.stl": "6bc491c03b5a0a643d7f8826cf3ab570348deb9342dfb4c524559c49c2985437",
    "motor_holder_so101_wrist_v1.stl": "9b3eee01fda44a936ffd43e91fc4356bd8cdc8e279e54f0e66736f3738512cc1",
    "robot-assemblies.toml": "699e23854c331a122fa273d84db15b3cfdc78d3417e7d8a5fbec50a52f79dff9",
    "robot-soft-gripper-camera.urdf": "a71b9e69d66c8bbf53e1608bb54733c10b126538be1b8b48e9a085fdd645709b",
    "rotation_pitch_so101_v1.stl": "70528fb6248f3072809d5a91c571bee14348692c47c0637fbf11260d0f1fb536",
    "soft-gripper-camera/body.stl": "6d718d14f943dafcf5ccc4b703375b91e3de24b87a8c3087bdb787a6d6e81135",
    "soft-gripper-camera/camera_mount.stl": "f6d8cf523a266e74665f91b7b44f53fb571d851e9dd40ed82fd5329c077052ad",
    "soft-gripper-camera/fixed_finger.stl": "26646acc0c0dc726b15b1831df07ed872a9b282134458b162fe6903cf752fac8",
    "soft-gripper-camera/moving_carrier.stl": "0aa13f3dc3987a1dd1e40aca1548ad0029c1577ebc2e9d1ffbde1cd14a391121",
    "soft-gripper-camera/moving_finger.stl": "5027f8d817ab6b21ce9339c12420008b99caaaa62c2954d8776185f9a814836f",
    "sts3215_03a_no_horn_v1.stl": "277c1bb22ca40a2ed11c33bf1777e9d5cdda5041973c1aa58ae0beaa9ec1686b",
    "sts3215_03a_v1.stl": "a3b9206d73815e96a5dd5cc9c62df6fd3442a5643bfdebcf8bed2fa0a8134e0a",
    "under_arm_so101_v1.stl": "b29737ef192d8be648835f6948c539c327777cd0fbfe9f98408cdb61880fe156",
    "upper_arm_so101_v1.stl": "01a121e9a04d142cb78a75d777b9d241883f3c7279e880e038d19f1fcd8ec6bf",
    "waveshare_mounting_plate_so101_v2.stl": "346ea3ee910a2df901d127068539f602cc3fd58079e6434ce4efd88b7d5a81e1",
    "wrist_roll_pitch_so101_v2.stl": "fcb60c7108a93a23a936a36fbd25c1f5c6360b4081a85056fef35617eac05d04",
}


def verified(data, name):
    return sha256(data).hexdigest() == CHECKSUMS[name]


def obtain(name, source):
    if source is not None:
        data = (source / name).read_bytes()
    else:
        for attempt in range(3):
            try:
                with urllib.request.urlopen(URL + name, timeout=30) as response:
                    data = response.read(8 * 1024 * 1024)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
    if not verified(data, name):
        raise ValueError(f"SHA-256 mismatch for {name} from {source or URL}")
    return data


def prepare(out, source=None):
    out = Path(out)
    if source is not None:
        source = Path(source)
    out.mkdir(parents=True, exist_ok=True)
    pending = []
    for name in CHECKSUMS:
        dest = out / name
        if dest.is_symlink() or dest.parent.is_symlink():
            raise ValueError(f"Refusing symlink at {dest} or its parent")
        if not dest.is_file() or not verified(dest.read_bytes(), name):
            pending.append(name)

    # Verify every new asset before publishing any. Install the URDF last.
    if pending:
        with TemporaryDirectory(dir=out) as scratch:
            def stage(name):
                dest = Path(scratch) / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(obtain(name, source))

            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(stage, pending))
            for name in sorted(pending, key=lambda path: path == URDF):
                dest = out / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                (Path(scratch) / name).replace(dest)
    return out / URDF


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("model"), help="Local model cache")
    cli.add_argument("--source", type=Path, help="Local directory containing the URDF and STLs")
    args = cli.parse_args()
    try:
        result = prepare(args.out, args.source)
    except (OSError, ValueError) as exc:
        cli.exit(1, f"Could not prepare the SO-101 model. {exc}\n")
    print(f"Verified {len(CHECKSUMS)} files for {result}")
