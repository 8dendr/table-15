# RUA and SO-101 source index

The [file index](files.csv) lists every archived file and symlink with a pinned GitHub link. The scanner hashes every file and matches each UTF-8 text line against seven topic patterns. This is a machine inventory. The [control review](../control.md) explains the paths inspected in detail.

## Revisions

| Source | Text files | Text lines | Binary files | Symlinks |
| --- | ---: | ---: | ---: | ---: |
| [rua release · dd2df95945](https://github.com/Hebbian-Robotics/rua/tree/dd2df95945eaeb27dae4c5b1d231ad92a52e6ee8) | 919 | 232,996 | 23 | 0 |
| [rua main · e355e7e63b](https://github.com/Hebbian-Robotics/rua/tree/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11) | 920 | 233,254 | 23 | 0 |
| [so101 driver · cebc667f5c](https://github.com/Hebbian-Robotics/so101/tree/cebc667f5c8df182d08f248ce0760b8e4e2e71a0) | 109 | 65,678 | 19 | 1 |

The release is RUA v0.3.0. Main is a frozen snapshot. Shared files count independently in each revision. Generated sources, lockfiles, docs, tests and text CAD files count as text. Files containing NUL bytes count as binary. The scanner records link targets without following them. No deployed service internals, live traffic, private setup files or downstream package trees are included.

## Matching lines by topic

Each CSV topic column counts matching lines. Multiple keywords in one topic count once per line. Topics overlap. Matches can include comments and unrelated uses of the same words. See the patterns in [audit.py](../../scripts/audit.py).

| Topic | Release | Main | Driver |
| --- | ---: | ---: | ---: |
| servo | 599 | 609 | 861 |
| calibration | 473 | 473 | 546 |
| motion | 3,114 | 3,121 | 369 |
| geometry | 596 | 596 | 76 |
| feedback | 1,543 | 1,551 | 104 |
| viewer | 183 | 183 | 138 |
| camera | 4,232 | 4,231 | 162 |

## RUA release to main

12 paths changed by file content or presence.

- [controller/src/control_loop/diagnostics.rs](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/controller/src/control_loop/diagnostics.rs) (modified)
- [controller/src/control_loop/diagnostics/motion.rs](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/controller/src/control_loop/diagnostics/motion.rs) (added)
- [controller/src/control_loop/mod.rs](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/controller/src/control_loop/mod.rs) (modified)
- [docs/cloud-quickstart.md](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/docs/cloud-quickstart.md) (modified)
- [docs/controller.md](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/docs/controller.md) (modified)
- [docs/so101-manual-control.md](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/docs/so101-manual-control.md) (modified)
- [examples/mujoco_sim/pyproject.toml](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/examples/mujoco_sim/pyproject.toml) (modified)
- [examples/mujoco_sim/uv.lock](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/examples/mujoco_sim/uv.lock) (modified)
- [examples/python/pyproject.toml](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/examples/python/pyproject.toml) (modified)
- [examples/python/uv.lock](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/examples/python/uv.lock) (modified)
- [server/src/profile/discovery.rs](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/server/src/profile/discovery.rs) (modified)
- [server/src/profile/discovery/tests.rs](https://github.com/Hebbian-Robotics/rua/blob/e355e7e63ba29861c4d5cf6b7386dd0fd6083b11/server/src/profile/discovery/tests.rs) (modified)

## Reproduce the scan

Run from the `twin/` folder with Python 3.10 or newer. The script downloads only the three pinned public source archives and checks each commit and tree digest before writing the index. Source code stays in memory. No RUA credentials, camera or robot connection are required.

```sh
python3 scripts/audit.py --out docs/audit
```

For an offline run, supply the matching GitHub tarballs.

```sh
python3 scripts/audit.py --release source.tgz --main main.tgz --driver driver.tgz --out docs/audit
```
