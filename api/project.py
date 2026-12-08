# api/project.py — GET /api/project?id=<id>
# One project's detail: project row, phases, updates, budget utilisation
# and detected issues. Mirrors the top half of app.py's Project Tracking page.
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from http.server import BaseHTTPRequestHandler

from _lib import store
from _lib.db import get_db
from _lib.http import log_server_error, query_params, send_error, send_json


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        params = query_params(self)
        raw_id = (params.get("id") or [None])[0]
        try:
            project_id = int(raw_id)
        except (TypeError, ValueError):
            send_error(self, 400, "Query parameter id must be an integer.")
            return
        try:
            db = get_db()
            project = store.get_project(db, project_id)
            if not project:
                send_error(self, 404, "Project not found.")
                return
            send_json(self, 200, {
                "project": project,
                "phases": store.get_project_phases(db, project_id),
                "updates": store.get_project_updates(db, project_id),
                "budget": store.get_budget_utilization(db, project_id),
                "issues": store.detect_project_issues(db, project_id),
            })
        except Exception:
            log_server_error("project: load failed")
            send_error(self, 500, "Could not load the project.")
