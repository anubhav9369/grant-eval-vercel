# api/reports.py — GET /api/reports
# Dashboard aggregations, verbatim from app.py's Reports page: the four
# metric cards, status distribution, budget utilisation by project, and
# the issues list + issues by type. Charts render client-side from this JSON.
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from http.server import BaseHTTPRequestHandler

from _lib import store
from _lib.db import get_db
from _lib.http import send_error, send_json


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            db = get_db()
            send_json(self, 200, store.reports_summary(db))
        except Exception:
            send_error(self, 500, "Could not load reports.")
