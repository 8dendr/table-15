#!/usr/bin/env python3
"""Index every regular file in three pinned GitHub source snapshots, without extracting them."""

import argparse
import csv
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import tarfile
from urllib.parse import quote
from urllib.request import urlopen

# Each tree digest covers the paths, kinds and file hashes independent of tar compression.
SNAPSHOTS = {
    "release": ("rua", "dd2df95945eaeb27dae4c5b1d231ad92a52e6ee8",
                "8156062d8ed48e45fd95ded7174f32dd4b5fba0575c5372723bc78b0c0880cb3"),
    "main": ("rua", "e355e7e63ba29861c4d5cf6b7386dd0fd6083b11",
             "a64d1254fffeb833958d0d7e74874092f5ff6dd61c3bba6493c1030bd81b0bb1"),
    "driver": ("so101", "cebc667f5c8df182d08f248ce0760b8e4e2e71a0",
               "58fa2c32f1de54d6c55fb42a265e2411004705f11744ac2ff4b42e952dcb3f87"),
}
TOPICS = {
    "servo": r"servo|sts3215|feetech|motor_id|goal_position|present_position|torque|encoder",
    "calibration": r"calibrat|homing_offset|range_m(?:in|ax)|joint_limit|joint_sign|joint_offset|upper_limits|lower_limits",
    "motion": r"trajectory|setpoint|gripper|jaw_angle|joint_speed|motion_authority|waypoint|tracking_error",
    "geometry": r"urdf|kinematic|self_collision|iksolver|surface_guard|tool_link|joint_origin|gripper_frame",
    "feedback": r"feedback|commanded_joints|measured_joints|controllerlink|sampled_unix|interlock|fencing_token",
    "viewer": r"three\.|react-three|robot(scene|model)|setrobotjoints|robot-scene|urdfloader|orbitcontrols|\.stl\b",
    "camera": r"camera|realsense|extrinsic|intrinsic|depth_frame|optical_frame",
}
PATTERNS = {k: re.compile(v) for k, v in TOPICS.items()}


def archive(label, local):
    if local:
        return local.read_bytes()
    repo, revision, _ = SNAPSHOTS[label]
    url = f"https://codeload.github.com/Hebbian-Robotics/{repo}/tar.gz/{revision}"
    with urlopen(url, timeout=90) as response:
        return response.read(40_000_000)


def scan(label, raw):
    repo, revision, expected = SNAPSHOTS[label]
    rows, manifest = [], []
    with tarfile.open(fileobj=BytesIO(raw), mode="r:gz") as source:
        if source.pax_headers.get("comment") != revision:
            raise ValueError(f"Unexpected source revision for {label}")
        for member in source:
            if member.isdir():
                continue
            path = member.name.split("/", 1)[1]
            if member.issym():
                kind, data = "link", member.linkname.encode()
            elif member.isfile() and member.size <= 12_000_000:
                kind, data = "file", source.extractfile(member).read()
            else:
                raise ValueError(f"Unexpected archive entry {path}")
            digest = sha256(data).hexdigest()
            manifest.append((path, kind, digest))
            text = None
            if kind == "file":
                if b"\0" in data:
                    kind = "binary"
                else:
                    # Fail on an unrecognized encoding instead of silently dropping a source line.
                    kind, text = "text", data.decode("utf-8")
            link = f"https://github.com/Hebbian-Robotics/{repo}/blob/{revision}/{quote(path)}"
            row = dict(snapshot=label, path=path, kind=kind, bytes=len(data), lines=0,
                       sha256=digest, source=link)
            row.update(dict.fromkeys(TOPICS, 0))
            if text is not None:
                for line_number, line in enumerate(text.splitlines(), 1):
                    lower = line.lower()
                    row["lines"] = line_number
                    for topic, pattern in PATTERNS.items():
                        if pattern.search(lower):
                            row[topic] += 1
            rows.append(row)
    tree = "".join(f"{p}\0{k}\0{s}\n" for p, k, s in sorted(manifest))
    if sha256(tree.encode()).hexdigest() != expected:
        raise ValueError(f"Source tree mismatch for {label}")
    return sorted(rows, key=lambda row: row["path"])


def summary(groups):
    out = [
        "# RUA and SO-101 source index", "",
        "The [file index](files.csv) lists every archived file and symlink with a pinned GitHub link. "
        "The scanner hashes every file and matches each UTF-8 text line against seven topic patterns. "
        "This is a machine inventory. The [control review](../control.md) explains the paths inspected in detail.", "",
        "## Revisions", "",
        "| Source | Text files | Text lines | Binary files | Symlinks |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for label, rows in groups.items():
        repo, rev, _ = SNAPSHOTS[label]
        counts = [sum(r["kind"] == k for r in rows) for k in ("text", "binary", "link")]
        lines = sum(r["lines"] for r in rows)
        url = f"https://github.com/Hebbian-Robotics/{repo}/tree/{rev}"
        out.append(f"| [{repo} {label} · {rev[:10]}]({url}) | {counts[0]} | {lines:,} | {counts[1]} | {counts[2]} |")
    out += [
        "", "The release is RUA v0.3.0. Main is a frozen snapshot. Shared files count independently "
        "in each revision. Generated sources, lockfiles, docs, tests and text CAD files count as text. "
        "Files containing NUL bytes count as binary. The scanner records link targets without following them. "
        "No deployed service internals, live traffic, private setup files or downstream package trees are included.", "",
        "## Matching lines by topic", "",
        "Each CSV topic column counts matching lines. Multiple keywords in one topic count once per line. "
        "Topics overlap. Matches can include comments and unrelated uses of the same words. "
        "See the patterns in [audit.py](../../scripts/audit.py).", "",
        "| Topic | Release | Main | Driver |", "| --- | ---: | ---: | ---: |",
    ]
    for topic in TOPICS:
        totals = [sum(r[topic] for r in rows) for rows in groups.values()]
        out.append(f"| {topic} | " + " | ".join(f"{v:,}" for v in totals) + " |")
    a, b = ({r["path"]: r for r in groups[label]} for label in ("release", "main"))
    changes = sorted(p for p in a.keys() | b.keys() if a.get(p, {}).get("sha256") != b.get(p, {}).get("sha256"))
    out += ["", "## RUA release to main", "",
            f"{len(changes)} paths changed by file content or presence.", ""]
    for path in changes:
        change = "added" if path not in a else "removed" if path not in b else "modified"
        out.append(f"- [{path}]({(b.get(path) or a[path])['source']}) ({change})")
    out += [
        "", "## Reproduce the scan", "",
        "Run from the `twin/` folder with Python 3.10 or newer. The script downloads only the three pinned public "
        "source archives and checks each commit and tree digest before writing the index. "
        "Source code stays in memory. No RUA credentials, camera or robot connection are required.", "",
        "```sh", "python3 scripts/audit.py --out docs/audit", "```", "",
        "For an offline run, supply the matching GitHub tarballs.", "",
        "```sh", "python3 scripts/audit.py --release source.tgz --main main.tgz --driver driver.tgz --out docs/audit", "```", "",
    ]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for label in SNAPSHOTS:
        parser.add_argument(f"--{label}", type=Path, help="Use a local GitHub source .tar.gz")
    parser.add_argument("--out", type=Path, default=Path("docs/audit"))
    args = parser.parse_args()
    groups = {k: scan(k, archive(k, getattr(args, k))) for k in SNAPSHOTS}
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "files.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(groups["release"][0]), lineterminator="\n")
        writer.writeheader()
        for rows in groups.values():
            writer.writerows(rows)
    (args.out / "README.md").write_text(summary(groups), encoding="utf-8")
    print(f"Indexed {sum(map(len, groups.values())):,} paths in {args.out}")


if __name__ == "__main__":
    main()
