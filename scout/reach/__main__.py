"""Scout's local interactive rehearsal. Never connects to RUA."""
import argparse
import json
import threading
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..planner import Pause
from .commands import describe, propose
from .row import PREFERENCE, tray, verified


def orient(text, top_down):
    if not top_down:
        return text
    return text.replace("Left", "Top").replace("left", "top").replace("right", "bottom")


def project(text, state, pending=None, *, top_down=False):
    request = propose(text, state, pending=pending)
    frames = []
    for move in request.moves:
        predicted = move.expected(state)
        frames.append({"pen": move.pen, "from": move.source, "to": move.destination,
                       "label": orient(move.describe(), top_down), "slots": predicted})
        state = predicted
    return {"intent": request.intent, "message": orient(request.response, top_down), "frames": frames,
            "after": orient(describe(state), top_down) if frames else "", "heard": text}


def rehearsal():
    slots = tray(("blue", "red", "yellow"))
    for words in ("what changed", "restore the row", "shuffle the pens",
                  "restore the row", "retrieve red pen", "put it back"):
        req = propose(words, slots)
        print(">", words, "\n ", req.response)
        for step in req.moves:
            # This test replaces a physical observation with the ideal result.
            slots = verified(slots, step, step.expected(slots))
            print("  ", step.describe())
        print("  Simulated.", describe(slots))
    if slots != tray():
        raise Pause("Rehearsal failed.")


class App:
    def __init__(self, frame=None, movie=None, microphone=None, top_down=False):
        self.assets = {"/": ("text/html; charset=utf-8",
                             Path(__file__).with_name("index.html").read_bytes())}
        order = ("blue", "red", "yellow")
        if frame:
            import cv2 as cv
            from .vision import read_order
            image = cv.imread(str(frame))
            order, _ = read_order(image, top_down=top_down)
            self.assets["/scan.jpg"] = ("image/jpeg", cv.imencode(".jpg", image)[1].tobytes())
        if movie:
            if movie.suffix.lower() != ".mp4" or movie.stat().st_size > 60_000_000:
                raise ValueError("Select an MP4 file smaller than 60 MB.")
            self.assets["/trial.mp4"] = ("video/mp4", movie.read_bytes())
        self.microphone = microphone
        self.audio_lock = threading.Lock()
        if microphone:
            from .listen import model
            self.model = model()
        self.start = tray(order)
        self.allowed = {orient(describe(self.start), top_down), "Simulation stopped. No more moves are queued."}
        self.config = {"topDown": top_down, "narrate": sys.platform == "darwin", "initial": self.start, "preference": PREFERENCE,
                       "frame": bool(frame), "movie": bool(movie), "microphone": microphone}

    def process(self, data):
        slots = data.get("slots")
        if (not isinstance(slots, list) or len(slots) != 5
                or any(v not in (*PREFERENCE, None) for v in slots)):
            raise Pause("Invalid tray.")
        text = data.get("text")
        if data.get("listen") is True:
            if not self.microphone or not self.audio_lock.acquire(blocking=False):
                raise Pause("Microphone unavailable.")
            try:
                from .listen import listen
                text = listen(self.model, self.microphone)
            finally:
                self.audio_lock.release()
        if not isinstance(text, str) or len(text) > 120:
            raise Pause("Use one short request.")
        pending = data.get("pending")
        previous = None
        if pending in PREFERENCE:
            previous = propose(f"get {pending}", tuple(slots))
        answer = project(text, tuple(slots), previous, top_down=self.config["topDown"])
        self.allowed.add(answer["message"])
        if answer["after"]:
            self.allowed.add("Simulated. " + answer["after"])
        return answer


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, mime, data):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        return self.headers.get("Host") == self.server.local

    def do_GET(self):
        if self.local() and self.path == "/config":
            self.respond(200, "application/json", json.dumps(self.server.app.config).encode())
        elif self.local() and self.path in self.server.app.assets:
            self.respond(200, *self.server.app.assets[self.path])
        else:
            self.send_error(404)

    def do_POST(self):
        if (not self.local() or self.path not in ("/request", "/speak")
                or self.headers.get("Origin") != "http://" + self.server.local
                or self.headers.get_content_type() != "application/json"):
            self.send_error(403)
            return
        try:
            size = int(self.headers["Content-Length"] or "0")
            if not 1 <= size <= 2048:
                raise Pause("Request too large.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise Pause("Expected one request.")
            if self.path == "/speak":
                from .narrate import wave
                value = data.get("message")
                if (sys.platform != "darwin" or not isinstance(value, str)
                        or value not in self.server.app.allowed):
                    self.send_error(403)
                    return
                self.respond(200, "audio/wav", wave(value))
                return
            response = self.server.app.process(data)
        except (ValueError, Pause) as err:
            response = {"error": str(err)}
        except Exception:
            response = {"error": "Request failed. Check microphone access or type a command."}
        self.respond(200, "application/json", json.dumps(response).encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Test the complete row without a server.")
    parser.add_argument("--port", type=int, default=8816)
    parser.add_argument("--frame", type=Path, help="Local 320 by 240 wrist image to seed the rehearsal.")
    parser.add_argument("--movie", type=Path, help="Optional local recording of a physical trial.")
    parser.add_argument("--mic", help="Exact local microphone name. Only listens on button press.")
    parser.add_argument("--top-down", action="store_true", help="Read horizontal pens from top to bottom.")
    args = parser.parse_args()
    if args.demo:
        rehearsal()
        return
    app = App(args.frame, args.movie, args.mic, args.top_down)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.local = f"127.0.0.1:{server.server_port}"
        server.app = app
        print(f"Scout rehearsal at http://{server.local}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
