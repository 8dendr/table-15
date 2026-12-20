"""One SQLite file per station. Only the serialized worker commits physical state."""

import json
import sqlite3
import time


class Memory:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS events
              (id INTEGER PRIMARY KEY, at REAL, kind TEXT, detail TEXT);
        """)

    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def save(self, kind, detail, **state):
        with self.db:
            self.db.executemany(
                "INSERT OR REPLACE INTO state VALUES (?,?)",
                [(k, json.dumps(v, allow_nan=False)) for k, v in state.items()],
            )
            self.db.execute(
                "INSERT INTO events(at,kind,detail) VALUES (?,?,?)",
                (time.time(), kind, str(detail)),
            )

    def history(self):
        return self.db.execute("SELECT kind,detail FROM events ORDER BY id").fetchall()

    def close(self):
        self.db.close()
