"""Loopback dashboard. Never imports or constructs a hardware controller."""

import argparse
import asyncio
import json
import os
from http import HTTPStatus
from pathlib import Path

from .lab import Lab
from .sync import Sync

STATIC = Path(__file__).parent / "static"
FILES = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/table.js": ("table.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
KEYS = ("SUPABASE_URL", "SUPABASE_SECRET_KEY", "SCOUT_WORKSPACE", "SCOUT_NODE")


def settings(offline, path=Path(".env.brain")):
    values = {}
    if not offline and path.exists():
        for line in path.read_text().splitlines():
            key, sep, val = line.partition("=")
            if sep and key.strip() in KEYS:
                values[key.strip()] = val.strip().strip("'\"")
    # Keep each backend key paired with the origin from the same source.
    if not offline and any(key in os.environ for key in KEYS[:2]):
        for key in KEYS[:2]:
            values[key] = os.getenv(key, "")
    return dict(
        url=values.get(KEYS[0], ""),
        key=values.get(KEYS[1], ""),
        workspace=os.getenv(KEYS[2], values.get(KEYS[2], "table-15")),
        node=os.getenv(KEYS[3], values.get(KEYS[3], "scout-mac")),
    )


class Dashboard:
    def __init__(self, lab, port, camera=None):
        self.lab = lab
        self.host = f"127.0.0.1:{port}"
        self.camera = camera
        self.refresh = asyncio.Event()
        self.generation = 0

    async def route(self, reader):
        raw = await reader.readuntil(b"\r\n\r\n")
        first, *lines = raw.decode("latin1").split("\r\n")
        method, path, _ = first.split()
        headers = {}
        for line in lines:
            if not line:
                continue
            name, value = line.split(":", 1)
            name = name.lower()
            if name in headers:
                raise ValueError
            headers[name] = value.strip()
        if (
            headers.get("host") != self.host
            or "transfer-encoding" in headers
            or (
                path not in FILES
                and (
                    headers.get("origin", "http://" + self.host) != "http://" + self.host
                    or headers.get("sec-fetch-site", "none") not in ("none", "same-origin")
                )
            )
        ):
            return 403, "application/json", {"error": "Use the local Scout URL."}
        if method == "GET" and path in FILES:
            file, mime = FILES[path]
            return 200, mime + "; charset=utf-8", (STATIC / file).read_bytes()
        if method == "POST" and path in ("/api/control", "/api/camera", "/api/plan"):
            if headers.get("content-type") != "application/json" or headers.get("x-scout") != "1":
                return 403, "application/json", {"error": "Use the Scout dashboard."}
            length = int(headers.get("content-length", "0"))
            if not 0 < length <= 4096:
                raise ValueError
            data = json.loads(await reader.readexactly(length))
            if not isinstance(data, dict):
                raise ValueError
            try:
                if path == "/api/plan":
                    result = self.lab.knowledge().interpret(data.get("text"))
                    if result.pop("change"):
                        result["reply"] = "Use the dashboard to edit a memory."
                    status = self.lab.store.status()
                    return (
                        200,
                        "application/json",
                        {
                            "preview": True,
                            **result,
                            "workspace": status["workspace"],
                            "sync": status["state"],
                            "last_sync": status["last_sync"],
                        },
                    )
                if path == "/api/camera":
                    if not self.camera:
                        raise ValueError("No camera configured.")
                    return 200, "image/jpeg", await self.camera.snapshot()
                self.generation += 1
                self.lab.request(data.get("action"), data.get("text", ""))
                self.refresh.set()
            except ValueError as exc:
                return 400, "application/json", {"error": str(exc)}
        elif not (method == "GET" and path == "/api/state"):
            return 404, "application/json", {"error": "Unknown endpoint."}
        return 200, "application/json", {**self.lab.snapshot(), "camera": bool(self.camera)}

    async def client(self, reader, writer):
        try:
            try:
                async with asyncio.timeout(7):
                    code, mime, data = await self.route(reader)
            except (
                ValueError,
                TimeoutError,
                asyncio.IncompleteReadError,
                asyncio.LimitOverrunError,
                RecursionError,
            ):
                code, mime, data = 400, "application/json", {"error": "Invalid request."}
            except Exception:
                code, mime, data = 500, "application/json", {"error": "Dashboard request failed."}
            body = data if isinstance(data, bytes) else json.dumps(data).encode()
            writer.write(
                (
                    f"HTTP/1.1 {code} {HTTPStatus(code).phrase}\r\n"
                    f"Content-Type: {mime}\r\nContent-Length: {len(body)}\r\n"
                    "Cache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n"
                    "Content-Security-Policy: default-src 'self'; img-src 'self' blob: data:; "
                    "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'\r\n"
                    "Connection: close\r\n\r\n"
                ).encode()
                + body
            )
            await writer.drain()
        except ConnectionError:
            pass
        finally:
            writer.close()

    async def replicate(self):
        while True:
            self.refresh.clear()
            await asyncio.to_thread(self.lab.store.sync)
            try:
                await asyncio.wait_for(self.refresh.wait(), 6)
                await asyncio.sleep(0.25)
            except TimeoutError:
                pass

    def voice_command(self, text):
        try:
            self.lab.request("say", text)
            self.refresh.set()
        except ValueError:
            self.lab.say("Please repeat one short command.")


async def serve(args):
    from .camera import Camera

    camera = Camera(args.robot, args.camera) if args.camera else None
    store = Sync(args.db, **settings(args.offline))
    lab = Lab(store)
    dashboard = Dashboard(lab, args.port, camera)
    tasks = []
    try:
        async with await asyncio.start_server(
            dashboard.client, "127.0.0.1", args.port, limit=16384
        ) as server:
            if store.status()["mode"] == "supabase":
                tasks.append(asyncio.create_task(dashboard.replicate()))
            if args.voice:
                from .audio import listen

                lab.voice = "Starting microphone"
                tasks.append(
                    asyncio.create_task(
                        listen(
                            dashboard.voice_command,
                            lambda s: setattr(lab, "voice", s),
                            generation=lambda: dashboard.generation,
                        )
                    )
                )
            print(
                f"Scout simulator • http://{dashboard.host} • {store.status()['mode']} memory",
                flush=True,
            )
            await server.serve_forever()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await lab.close()
        await asyncio.to_thread(store.close)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", default="data/brain.db", help="Dedicated brain cache")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Use only local memory. Disable cloud, camera and voice.",
    )
    parser.add_argument(
        "--voice", action="store_true", help="Enable OpenAI microphone transcription."
    )
    parser.add_argument("--camera", help="Optional read-only RUA preview camera name")
    parser.add_argument("--robot", help="Assigned robot UUID for preview")
    args = parser.parse_args()
    if bool(args.robot) != bool(args.camera):
        parser.error("Pass --camera and --robot together.")
    if args.offline and (args.voice or args.camera):
        parser.error("Offline mode cannot use voice or camera.")
    if not 1 <= args.port <= 65535:
        parser.error("Invalid port.")
    try:
        asyncio.run(serve(args))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
