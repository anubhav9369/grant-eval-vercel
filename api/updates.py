# api/updates.py — POST /api/updates
# Add a progress update to a project phase. Mirrors app.py's Project
# Tracking progress form: update text required, progress 0–100, budget
# used capped at the phase's remaining budget, and the project status
# transitions (active on progress > 0, completed at 100%).
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from http.server import BaseHTTPRequestHandler

from _lib import store
from _lib.db import get_db
from _lib.http import log_server_error, read_json, send_error, send_json


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        data = read_json(self)
        if data is None:
            send_error(self, 400, "Invalid JSON body.")
            return
        try:
            project_id = int(data.get("project_id"))
            phase_id = int(data.get("phase_id"))
            progress = int(data.get("progress_percentage", 0))
            budget_used = float(data.get("budget_used", 0))
        except (TypeError, ValueError):
            send_error(self, 400,
                       "project_id, phase_id, progress_percentage and "
                       "budget_used must be numbers.")
            return
        update_text = (data.get("update_text") or "").strip()
        if not update_text:
            send_error(self, 400, "Please provide an update description.")
            return
        if progress < 0 or progress > 100:
            send_error(self, 400, "progress_percentage must be 0–100.")
            return
        if budget_used < 0:
            send_error(self, 400, "budget_used must be 0 or more.")
            return
        try:
            db = get_db()
            project = store.get_project(db, project_id)
            if not project:
                send_error(self, 404, "Project not found.")
                return
            phases = store.get_project_phases(db, project_id)
            phase = next((p for p in phases if int(p["id"]) == phase_id), None)
            if phase is None:
                send_error(self, 404, "Phase not found for this project.")
                return
            allocated = float(phase.get("allocated_budget") or 0)
            used = store.phase_budget_used(db, project_id, phase_id)
            remaining = max(0.0, allocated - used)
            if remaining > 0 and budget_used > remaining:
                send_error(
                    self, 400,
                    f"Budget used exceeds the phase's remaining budget "
                    f"(${remaining:,.2f}).")
                return
            store.add_project_update(db, project_id, phase_id, update_text,
                                     progress, budget_used)
            project = store.get_project(db, project_id)
        except Exception:
            log_server_error("updates: save failed")
            send_error(self, 500, "Could not save the update.")
            return
        send_json(self, 201, {"ok": True, "status": project.get("status")})

    def do_GET(self):
        send_error(self, 405, "Use POST with a JSON body.")
