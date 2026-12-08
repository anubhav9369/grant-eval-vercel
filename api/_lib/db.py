# api/_lib/db.py — database layer.
#
# Two backends behind one small interface (execute / execute_write /
# init_schema), so the CRUD logic in store.py never sees which one is live:
#
# 1. Turso (libSQL) — used when TURSO_DATABASE_URL is set. A minimal
#    stdlib-urllib client for the Turso HTTP API (libsql sqld protocol):
#    POST {TURSO_DATABASE_URL}/v2/pipeline with
#    {"requests": [{"type": "execute", "stmt": {"sql": ..., "args": [...]}}]}
#    and header "Authorization: Bearer {TURSO_AUTH_TOKEN}".
#    No third-party driver is needed. The URL is normalized in
#    TursoDB.__init__ (libsql:// -> https://) because urllib cannot
#    open a libsql:// URL at all; see _normalize_turso_url.
# 2. Local SQLite fallback — used when TURSO_DATABASE_URL is unset.
#    Path from LOCAL_DB_PATH (default /tmp/grants.db). This is what local
#    dev, the smoke tests and the parity harness use.
#
# Env vars (names only — never put real values in the repo):
#   TURSO_DATABASE_URL, TURSO_AUTH_TOKEN, LOCAL_DB_PATH
import json
import os
import sqlite3
import urllib.error
import urllib.request

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        abstract TEXT,
        researcher_name TEXT DEFAULT '',
        institution TEXT DEFAULT '',
        total_budget REAL DEFAULT 0,
        start_date TEXT,
        end_date TEXT,
        status TEXT DEFAULT 'planning',
        predicted_acceptance REAL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS project_phases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER,
        phase_name TEXT NOT NULL,
        allocated_budget REAL DEFAULT 0,
        start_date TEXT,
        end_date TEXT,
        status TEXT DEFAULT 'planned',
        FOREIGN KEY (project_id) REFERENCES projects (id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS project_updates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER,
        phase_id INTEGER,
        update_text TEXT,
        progress_percentage INTEGER DEFAULT 0,
        budget_used REAL DEFAULT 0,
        update_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (project_id) REFERENCES projects (id),
        FOREIGN KEY (phase_id) REFERENCES project_phases (id)
    )
    """,
]

# Same migration as app.py's init_db(): add the three columns if a
# pre-existing DB lacks them.
MIGRATION_COLUMNS = [
    ("researcher_name", "''"),
    ("institution", "''"),
    ("predicted_acceptance", "0"),
]


def _encode_arg(value):
    """Encode one Python value as a libsql HTTP API argument."""
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    return {"type": "text", "value": str(value)}


def _decode_cell(cell):
    if cell is None:
        return None
    ctype = cell.get("type")
    value = cell.get("value")
    if ctype == "null" or value is None:
        return None
    if ctype == "integer":
        return int(value)
    if ctype == "float":
        return float(value)
    if ctype == "blob":
        import base64
        return base64.b64decode(value)
    return value


def _decode_turso_result(result):
    """Turn one pipeline 'execute' result into (rows, affected, lastrowid)."""
    cols = [c["name"] for c in result.get("cols", [])]
    rows = [
        {cols[i]: _decode_cell(cell) for i, cell in enumerate(row)}
        for row in result.get("rows", [])
    ]
    lastrowid = result.get("last_insert_rowid")
    return rows, int(result.get("affected_row_count") or 0), (
        int(lastrowid) if lastrowid not in (None, "") else None)


def _normalize_turso_url(url):
    """Return the HTTPS base URL for the Turso HTTP API.

    TURSO_DATABASE_URL is a libsql:// URL (e.g.
    libsql://grant-eval-anubhav-verma.turso.io). Python's urllib does
    not know the ``libsql`` scheme and raises ``URLError: unknown url
    type: 'libsql'`` before any request leaves the function, so every
    Turso call fails. The /v2/pipeline endpoint is plain HTTPS on the
    same host, so rewrite libsql:// to https://. An explicit http(s)://
    URL is kept as-is. A trailing slash is stripped.
    """
    url = url.strip().rstrip("/")
    if url.startswith("libsql://"):
        url = "https://" + url[len("libsql://"):]
    return url


class TursoDB:
    """Minimal Turso/libSQL HTTP client (sqld v2/pipeline protocol)."""

    def __init__(self, url, token, opener=None):
        self.url = _normalize_turso_url(url)
        self.token = token
        self._opener = opener or urllib.request.urlopen

    def _pipeline(self, statements):
        """statements: list of (sql, args). Returns list of decoded results."""
        payload = {
            "requests": [
                {
                    "type": "execute",
                    "stmt": {
                        "sql": sql,
                        "args": [_encode_arg(a) for a in args],
                    },
                }
                for sql, args in statements
            ]
        }
        req = urllib.request.Request(
            self.url + "/v2/pipeline",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
        )
        req.add_header("Content-Type", "application/json")
        req.add_header("Authorization", "Bearer " + self.token)
        try:
            with self._opener(req, timeout=30) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Turso request failed (HTTP {e.code})") from e
        results = []
        for entry in body.get("results", []):
            if entry.get("type") == "error":
                err = entry.get("error", {})
                raise RuntimeError(
                    "Turso error: " + str(err.get("message", err)))
            results.append(
                _decode_turso_result(entry["response"]["result"]))
        return results

    def execute(self, sql, args=()):
        (rows, _affected, _lastrowid), = self._pipeline([(sql, tuple(args))])
        return rows

    def execute_write(self, sql, args=()):
        (_rows, affected, lastrowid), = self._pipeline(
            [(sql, tuple(args))])
        return {"affected": affected, "lastrowid": lastrowid}

    def table_columns(self, table):
        try:
            rows = self.execute(f"PRAGMA table_info({table})")
        except Exception:
            return None
        return {r["name"] for r in rows} if rows else set()

    def init_schema(self):
        for stmt in SCHEMA_STATEMENTS:
            self.execute_write(stmt)
        cols = self.table_columns("projects")
        if cols is not None:
            for col, default in MIGRATION_COLUMNS:
                if col not in cols:
                    self.execute_write(
                        f"ALTER TABLE projects ADD COLUMN {col} TEXT DEFAULT {default}")


class SQLiteDB:
    """Local SQLite fallback (stdlib sqlite3)."""

    def __init__(self, path):
        self.path = path

    def _connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def execute(self, sql, args=()):
        conn = self._connect()
        try:
            cur = conn.execute(sql, tuple(args))
            return [dict(row) for row in cur.fetchall()]
        finally:
            conn.close()

    def execute_write(self, sql, args=()):
        conn = self._connect()
        try:
            cur = conn.execute(sql, tuple(args))
            conn.commit()
            return {"affected": cur.rowcount, "lastrowid": cur.lastrowid}
        finally:
            conn.close()

    def table_columns(self, table):
        rows = self.execute(f"PRAGMA table_info({table})")
        return {r["name"] for r in rows}

    def init_schema(self):
        for stmt in SCHEMA_STATEMENTS:
            self.execute_write(stmt)
        cols = self.table_columns("projects")
        for col, default in MIGRATION_COLUMNS:
            if col not in cols:
                self.execute_write(
                    f"ALTER TABLE projects ADD COLUMN {col} TEXT DEFAULT {default}")


_DB = None


def get_db():
    """Return the configured backend (singleton per warm instance).

    Turso when TURSO_DATABASE_URL is set (TURSO_AUTH_TOKEN required),
    otherwise the local SQLite fallback.
    """
    global _DB
    if _DB is not None:
        return _DB
    url = os.environ.get("TURSO_DATABASE_URL")
    if url:
        token = os.environ.get("TURSO_AUTH_TOKEN")
        if not token:
            raise RuntimeError(
                "TURSO_DATABASE_URL is set but TURSO_AUTH_TOKEN is missing.")
        _DB = TursoDB(url, token)
    else:
        _DB = SQLiteDB(os.environ.get("LOCAL_DB_PATH", "/tmp/grants.db"))
    _DB.init_schema()
    return _DB


def reset_db_cache():
    """Tests only: drop the singleton so a fresh backend is built."""
    global _DB
    _DB = None
