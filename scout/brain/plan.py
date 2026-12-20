"""Ask a local dashboard to resolve one request. Never sends control commands."""

import argparse
import http.client
import json


def lookup(text: str, port: int = 8765) -> dict:
    """Return a proposal, including its memory version and last sync status."""
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        client.request(
            "POST",
            "/api/plan",
            json.dumps({"text": text}),
            {"Content-Type": "application/json", "X-Scout": "1"},
        )
        reply = client.getresponse()
        data = json.loads(reply.read(32768))
        if reply.status != 200 or not isinstance(data, dict) or data.get("preview") is not True:
            raise ValueError("Plan unavailable.")
        return data
    finally:
        client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", help="One quoted phrase to look up")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        print(json.dumps(lookup(args.request, args.port), indent=2, ensure_ascii=False))
    except (OSError, ValueError, http.client.HTTPException):
        parser.error("Start the local Scout dashboard and check your request and port.")
