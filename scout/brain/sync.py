"""A small, offline-first event log. Only the server process sees a Supabase key."""

import http.client
import json
import math
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode, urlsplit

PAGE = 100
TIMEOUT = 4.0
CYCLE = 12.0
FIELDS = "id,workspace,node,ts,kind,payload"


def _label(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 128 or "\0" in value:
        raise ValueError("Use a nonempty label of at most 128 characters.")
    return value


def _encoded(event):
    if set(event) != set(FIELDS.split(",")) or str(uuid.UUID(event["id"])) != event["id"]:
        raise ValueError("Malformed event identity.")
    for name in ("workspace", "node", "kind"):
        _label(event[name])
    if not isinstance(event["payload"], dict) or not (
        math.isfinite(event["ts"]) and event["ts"] > 0
    ):
        raise ValueError("Malformed event data.")
    result = json.dumps(event, allow_nan=False, separators=(",", ":"))
    if len(result) > 65536:
        raise ValueError("Scout memory accepts only small JSON records, up to 64 KiB.")
    return result


class Sync:
    """Append locally on the application thread. Call sync() from a background job."""

    def __init__(self, path: str, workspace: str, node: str, url: str = "", key: str = ""):
        self.workspace, self.node = _label(workspace), _label(node)
        self._url = (url or "").strip().rstrip("/")
        self._key = (key or "").strip()
        self._hosted = bool(self._url or self._key)
        self._error = None
        self._last = None
        self._lock = threading.RLock()
        self._network = threading.Lock()
        self._cursor = ""
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False, timeout=3)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS brain_events (
                scope TEXT, workspace TEXT, id TEXT, ts REAL, body TEXT, pending INTEGER,
                PRIMARY KEY (scope,workspace,id)
            )
        """)
        # An offline rehearsal must never upload itself if credentials are added later.
        scope = self._url
        if self._hosted:
            try:
                parsed = urlsplit(self._url)
                _ = parsed.port
            except ValueError:
                parsed = urlsplit("")
            if not (
                parsed.hostname
                and parsed.scheme == "https"
                and not parsed.username
                and not parsed.password
                and not parsed.path
                and not parsed.query
                and not parsed.fragment
                and self._key
            ):
                # Do not persist a pasted dashboard link containing URL credentials.
                scope = "misconfigured"
                self._error = "Configure both a trusted Supabase HTTPS origin and backend key."
            elif not (self._key.startswith("sb_secret_") or self._key.count(".") == 2):
                self._error = "Use a server-only Supabase secret or legacy service_role key."
        self._misconfigured = bool(self._error)
        self._scope = (scope, self.workspace)

    def append(self, kind: str, payload: dict) -> dict:
        event = {
            "id": str(uuid.uuid4()),
            "workspace": self.workspace,
            "node": self.node,
            # PostgREST can return float8 with only 15 significant digits.
            "ts": round(time.time(), 5),
            "kind": kind,
            "payload": payload,
        }
        body = _encoded(event)
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO brain_events VALUES (?,?,?,?,?,?)",
                (*self._scope, event["id"], event["ts"], body, int(self._hosted)),
            )
        return json.loads(body)

    def _rows(self, clause):
        with self._lock:
            rows = self._db.execute(
                "SELECT body FROM brain_events WHERE scope=? AND workspace=? " + clause,
                self._scope,
            ).fetchall()
        return [json.loads(body) for (body,) in rows]

    def events(self) -> list[dict]:
        return self._rows("ORDER BY ts,id")

    def status(self) -> dict:
        with self._lock:
            pending = self._db.execute(
                "SELECT count(*) FROM brain_events WHERE scope=? AND workspace=? AND pending=1",
                self._scope,
            ).fetchone()[0]
            if not self._hosted:
                state = "local"
            elif self._error:
                state = (
                    "error"
                    if self._misconfigured or not self._error.startswith("Offline")
                    else "offline"
                )
            elif pending or self._cursor or self._last is None:
                state = "pending"
            else:
                state = "synced"
            return {
                "mode": "supabase" if self._hosted else "local",
                "state": state,
                "pending": pending,
                "last_sync": self._last,
                "error": self._error,
                "workspace": self.workspace,
                "node": self.node,
            }

    def _request(self, params, deadline, batch=None):
        # HTTPSConnection does not follow redirects or leak credentials into query strings.
        budget = deadline - time.monotonic()
        if budget <= 0:
            raise TimeoutError
        url = urlsplit(self._url)
        client = http.client.HTTPSConnection(url.hostname, url.port, timeout=min(TIMEOUT, budget))
        headers = {"apikey": self._key, "Accept": "application/json"}
        if not self._key.startswith("sb_secret_"):
            headers["Authorization"] = "Bearer " + self._key
        path = "/rest/v1/scout_events?" + urlencode(params)
        body = None
        if batch:
            headers.update(
                {
                    "Content-Type": "application/json",
                    "Prefer": "resolution=ignore-duplicates,return=minimal",
                }
            )
            body = json.dumps(batch).encode()
        else:
            # A project can cap Data API responses below our requested page size.
            headers["Prefer"] = "count=exact"
        try:
            client.request("POST" if batch else "GET", path, body, headers)
            response = client.getresponse()
            if not 200 <= response.status < 300:
                raise _Rejected(response.status)
            if not batch:
                data = json.loads(response.read(8_000_000))
                if not isinstance(data, list) or len(data) > PAGE:
                    raise ValueError("Invalid event page")
                remaining = response.getheader("Content-Range")
                if isinstance(remaining, str) and remaining.split("/")[-1].isdigit():
                    more = int(remaining.split("/")[-1]) > len(data)
                else:
                    more = len(data) == PAGE
                if more and not data:
                    raise ValueError("Empty event page")
                return data, more
        finally:
            client.close()

    def _receive(self, rows):
        # Confirm each pending event only after seeing its id AND contents on the server.
        cursor = self._cursor
        with self._lock, self._db:
            for event in rows:
                body = _encoded(event)
                ident = event["id"]
                if event["workspace"] != self.workspace or ident <= cursor:
                    raise ValueError("Invalid workspace or out-of-order ID")
                cursor = ident
                old = self._db.execute(
                    "SELECT body FROM brain_events WHERE scope=? AND workspace=? AND id=?",
                    (*self._scope, ident),
                ).fetchone()
                if old and json.loads(old[0]) != event:
                    raise ValueError("Conflicting event ID")
                if old:
                    self._db.execute(
                        "UPDATE brain_events SET pending=0 WHERE scope=? AND workspace=? AND id=? AND pending=1",
                        (*self._scope, ident),
                    )
                else:
                    self._db.execute(
                        "INSERT INTO brain_events VALUES (?,?,?,?,?,0)",
                        (*self._scope, ident, event["ts"], body),
                    )
        self._cursor = cursor

    def sync(self) -> None:
        """Send one bounded batch and reconcile a small team's history, including late arrivals."""
        if not self._hosted or self._misconfigured or not self._network.acquire(blocking=False):
            return
        try:
            end = time.monotonic() + CYCLE
            batch = self._rows(f"AND pending=1 ORDER BY ts,id LIMIT {PAGE}")
            if batch:
                self._request({"on_conflict": "workspace,id"}, end, batch)
            while time.monotonic() < end:
                params = {
                    "select": FIELDS,
                    "workspace": "eq." + self.workspace,
                    "order": "id.asc",
                    "limit": PAGE,
                }
                if self._cursor:
                    params["id"] = "gt." + self._cursor
                rows, more = self._request(params, end)
                self._receive(rows)
                if not more:
                    self._cursor = ""
                    self._last = time.time()
                    break
            self._error = None
        except _Rejected as exc:
            self._error = f"Supabase HTTP {exc.args[0]}. Check the project, migration and key."
        except (OSError, http.client.HTTPException):
            self._error = "Offline. Saved locally for retry."
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            self._error = "Invalid or conflicting cloud event. Check the project and schema."
        finally:
            self._network.release()

    def close(self):
        with self._network, self._lock:
            self._db.close()


class _Rejected(Exception):
    """Only a status code is safe to surface to the dashboard."""
