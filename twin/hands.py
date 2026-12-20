"""Opt-in MacBook hand landmarks. Only coordinates leave this adapter."""

from pathlib import Path
import subprocess
import threading
import time

WIDTH, HEIGHT = 640, 360
FFMPEG = (
    "ffmpeg",
    "-nostdin",
    "-hide_banner",
    "-loglevel",
    "error",
    "-probesize",
    "32",
    "-analyzeduration",
    "0",
    "-f",
    "avfoundation",
    "-framerate",
    "30",
    "-video_size",
    "1280x720",
    "-i",
    "MacBook Pro Camera:none",
    "-an",
    "-vf",
    f"scale={WIDTH}:{HEIGHT}",
    "-pix_fmt",
    "rgb24",
    "-f",
    "rawvideo",
    "pipe:1",
)
MAX_AGE_MS = 400


def timestamp():
    return time.monotonic_ns() // 1_000_000


def detector(model=None):
    base = Path(__file__).resolve().parent
    model = model or base / "model" / "hand.task"
    if not model.is_file():
        raise FileNotFoundError("Run python scripts/install_hands.py first")
    import mediapipe as mp
    import numpy as np

    vision = mp.tasks.vision
    options = vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=2,
        min_hand_detection_confidence=0.60,
        min_hand_presence_confidence=0.60,
    )
    landmarker = vision.HandLandmarker.create_from_options(options)

    def predict(frame, stamp):
        rgb = np.frombuffer(frame, np.uint8).reshape(HEIGHT, WIDTH, 3)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = landmarker.detect_for_video(image, stamp)
        if len(result.hand_landmarks) != 1:
            return []
        return [[1.0 - p.x, p.y] for p in result.hand_landmarks[0]]

    return predict, landmarker.close


def read_frame(stream):
    size = WIDTH * HEIGHT * 3
    frame = bytearray()
    while len(frame) < size:
        chunk = stream.read(size - len(frame))
        if not chunk:
            raise EOFError("MacBook Pro Camera unavailable. Check Camera access and FFmpeg.")
        frame.extend(chunk)
    return frame


def empty(stamp=0, error=None):
    packet = {"points": [], "stamp": stamp}
    if error:
        packet["error"] = error
    return packet


class Hands:
    """One worker per opted-in server, never one per HTTP request."""

    def __init__(self):
        self._latest = empty()
        self._closed = threading.Event()
        self._worker = None
        self._proc = None
        try:
            self._predict, self._release = detector()
        except Exception as exc:
            self._latest = empty(error=f"Hand model unavailable. {exc}")
            return
        try:
            self._proc = subprocess.Popen(
                FFMPEG, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0
            )
        except OSError as exc:
            self._release()
            self._latest = empty(error=f"Cannot start FFmpeg. {exc}")
            return
        self._worker = threading.Thread(target=self._read, daemon=True, name="hand-landmarks")
        self._worker.start()

    def _read(self):
        try:
            while not self._closed.is_set():
                frame = read_frame(self._proc.stdout)
                stamp = max(timestamp(), self._latest["stamp"] + 1)
                points = self._predict(frame, stamp)
                if len(points) == 21 and all(0 <= v <= 1 for point in points for v in point):
                    self._latest = {"points": points, "stamp": stamp}
                else:
                    self._latest = empty(stamp)
        except Exception as exc:
            self._latest = empty(timestamp(), str(exc))
        finally:
            self._proc.stdout.close()
            self._stop()
            self._release()

    def get(self):
        frame = self._latest
        if self._closed.is_set():
            return empty()
        if "error" not in frame and frame["stamp"] and timestamp() - frame["stamp"] > MAX_AGE_MS:
            return empty(frame["stamp"], "Camera frame expired")
        return frame.copy()

    def _stop(self):
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait(timeout=1)

    def close(self):
        self._closed.set()
        self._stop()
        if self._worker:
            self._worker.join(timeout=2)
