"""Read-only, loopback-only SO-101 twin. No motion/session or credential endpoints."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import os
import subprocess
import threading
import time
from urllib.parse import urlsplit
import uuid
import xml.etree.ElementTree as ET

from scripts.model import CHECKSUMS, URDF, verified

BASE = Path(__file__).resolve().parent
PROFILE = json.loads((BASE / "fixtures/table15.json").read_text())
NAMES = PROFILE["names"]
WALK = json.loads((BASE / "fixtures/pick-place.json").read_text())
CHECK = json.loads((BASE / "fixtures/gripper-check.json").read_text())


def vector(item, size):
    if not isinstance(item, list) or len(item) != size or any(
        type(v) not in (int, float) or not math.isfinite(v) for v in item
    ):
        raise ValueError("Invalid vector")
    return item


def parse_model():
    """Export the pinned URDF graph unmodified, in metres and radians."""
    for name in CHECKSUMS:
        if not verified((BASE / "model" / name).read_bytes(), name):
            raise ValueError(f"Wrong asset digest for {name}")
    root = ET.parse(BASE / "model" / URDF).getroot()

    def vec(obj, key):
        return [float(v) for v in obj.get(key, "0 0 0").split()]

    def origin(obj):
        o = obj.find("origin")
        if o is None:
            return {}
        return {"xyz": vec(o, "xyz"), "rpy": vec(o, "rpy")}

    links = {}
    for link in root.findall("link"):
        items = links[link.get("name")] = []
        for vis in link.findall("visual"):
            mesh = vis.find("geometry/mesh")
            if mesh is None:
                shape = {"box": vec(vis.find("geometry/box"), "size")}
            else:
                name = mesh.get("filename")
                if name not in CHECKSUMS or mesh.get("scale") is not None:
                    raise ValueError("Unknown mesh or scale")
                shape = {"mesh": name}
            items.append({**origin(vis), **shape})
    joints = []
    for joint in root.findall("joint"):
        name = joint.get("name")
        spec = dict(name=name, parent=joint.find("parent").get("link"),
                    child=joint.find("child").get("link"), **origin(joint))
        if joint.get("type") == "revolute":
            limit = joint.find("limit")
            spec.update(index=NAMES.index(name), axis=vec(joint.find("axis"), "xyz"),
                        nominal=[float(limit.get(k)) for k in ("lower", "upper")])
        elif joint.get("type") != "fixed":
            raise ValueError("Unsupported joint")
        joints.append(spec)
    return {"links": links, "joints": joints}


def decode(state, now_ns):
    if len(state["arms"]) != 1 or state["joint_names"] != NAMES[:5]:
        raise ValueError("Incompatible arm")
    a = state["arms"][0]
    if a.get("base_pose") is not None or "TPU" not in state["description"]:
        raise ValueError("Expected single-arm TPU model in base frame")
    age = (now_ns - int(a["sampled_unix_nano"])) / 1e9
    if not -0.5 <= age < 1:
        raise ValueError("Stale telemetry or clock skew")
    xyz = vector(a["tool"]["position"], 3)
    return dict(q=vector(a["measured_joints"], 5), opening=vector([a["gripper_opening"]], 1)[0],
                mm=[x * 1000 for x in xyz], mode=a["mode"], fault=bool(a.get("fault") or
                a.get("interlocks") or a.get("active_trip")), age=age,
                stamp=str(a["sampled_unix_nano"]))


class Feedback:
    def __init__(self, robot):
        self.robot = robot
        self.lock = threading.Lock()
        self.cached = None
        self.read_at = -math.inf

    def get(self):
        if not self.robot:
            return {"error": "Replay only"}
        with self.lock:
            if time.monotonic() - self.read_at < .2:
                return self.cached
            try:
                record = subprocess.run(["rua", "state", "--raw", "--robot", self.robot],
                                        capture_output=True, check=True, timeout=2.5)
                self.cached = decode(json.loads(record.stdout), time.time_ns())
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, IndexError):
                self.cached = {"error": "No fresh compatible RUA state"}
            self.read_at = time.monotonic()
            return self.cached


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.headers.get("Host") not in self.server.hosts or self.headers.get(
            "Sec-Fetch-Site", "none") not in {"same-origin", "none"}:
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path == "/api/state":
            body = json.dumps(self.server.feedback.get(), allow_nan=False).encode()
            mime = "application/json"
        elif path == "/api/hand" and self.server.hands:
            body = json.dumps(self.server.hands.get(), allow_nan=False).encode()
            mime = "application/json"
        elif path == "/api/rig":
            body = self.server.rig
            mime = "application/json"
        elif path in self.server.files:
            file = self.server.files[path]
            body = file.read_bytes()
            mime = {".js": "text/javascript", ".html": "text/html", ".css": "text/css",
                    ".jpg": "image/jpeg", ".json": "application/json"}.get(file.suffix.lower(), "application/octet-stream")
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store" if path.startswith("/api/") else "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; "
                         "script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=8815)
    cli.add_argument("--live", action="store_true", help="Read state from RUA_ROBOT UUID")
    cli.add_argument("--still", type=Path, help="Local D435 JPG inspection image, never uploaded")
    cli.add_argument("--hands", action="store_true", help="Show 2D landmarks from the built-in Mac camera")
    cli.add_argument("--sort", type=Path, help="Read a local scene.json and cropped scene.jpg")
    args = cli.parse_args()
    try:
        robot = str(uuid.UUID(os.environ["RUA_ROBOT"])) if args.live else None
    except (KeyError, ValueError):
        cli.error("Set RUA_ROBOT to the assigned UUID for --live or omit --live for replay.")
    files = {"/": BASE / "web/index.html"}
    for f in ("style.css", "app.js", "motion.js", "scene.js", "sorting.js"):
        files["/" + f] = BASE / "web" / f
    for f in ("three.core.js", "three.module.js", "STLLoader.js", "OrbitControls.js"):
        files["/vendor/" + f] = BASE / "vendor" / f
    for f in CHECKSUMS:
        if f.endswith(".stl"):
            files["/model/" + f] = BASE / "model" / f
    if args.sort:
        files["/api/scene.json"] = args.sort / "scene.json"
        files["/api/scene.jpg"] = args.sort / "scene.jpg"
    if args.still:
        if args.still.suffix.lower() != ".jpg" or args.still.read_bytes()[:2] != b"\xff\xd8":
            cli.error("Provide a JPEG inspection still")
        files["/api/still.jpg"] = args.still
    if any(not f.is_file() for f in files.values()):
        cli.error("Missing assets. Run python3 scripts/prepare.py from twin/ first.")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.files = files
    server.hosts = {f"{h}:{server.server_port}" for h in ("127.0.0.1", "localhost")}
    server.feedback = Feedback(robot)
    metrics = json.loads((BASE / "vision/estimate/provisional.json").read_text())
    server.rig = json.dumps(dict(**parse_model(), profile=PROFILE, samples=WALK, check=CHECK,
                                 median=metrics["holdout_nearest_surface"]["median_mm"], hands=args.hands,
                                 live=args.live, still=bool(args.still), sorting=bool(args.sort))).encode()
    server.hands = None
    if args.hands:
        from hands import Hands
        print("MacBook camera active while this process runs. Ctrl-C to exit.", flush=True)
        server.hands = Hands()
    print(f"Scout twin at http://127.0.0.1:{server.server_port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if server.hands:
            server.hands.close()
        server.server_close()


if __name__ == "__main__":
    main()
