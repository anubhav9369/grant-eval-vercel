# api/_lib/http.py — shared request/response helpers for the API handlers.
import json
import sys
import traceback
from urllib.parse import parse_qs, urlparse


def log_server_error(context):
    """Print an exception's type/message + traceback to stderr (server
    logs only). Call this in every 500 handler so the next failure is
    diagnosable from the Vercel runtime logs. Never send internals to
    the client — client error messages stay generic."""
    print(f"[server-error] {context}", file=sys.stderr)
    traceback.print_exc()


def read_json(handler):
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def query_params(handler):
    return parse_qs(urlparse(handler.path).query)


def send_json(handler, status, payload):
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def send_error(handler, status, message):
    send_json(handler, status, {"error": message})
