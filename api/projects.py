# api/projects.py — GET /api/projects (list, with phases) and
# POST /api/projects (create a project + its phases).
# Mirrors app.py's Project Setup page: title required, end date must be
# after start date, phase budgets warned (not blocked) when they differ
# from the total budget. Phase dates are sequential, each phase lasting
# its duration in days (first phase starts on the project start date).
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(__file__))

from http.server import BaseHTTPRequestHandler

from _lib import store
from _lib.db import get_db
from _lib.http import log_server_error, query_params, read_json, send_error, send_json


def _parse_date(value):
    return datetime.strptime(value, "%Y-%m-%d").date()


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            db = get_db()
            projects = store.get_projects(db)
            out = []
            for p in projects:
                item = dict(p)
                item["phases"] = store.get_project_phases(db, p["id"])
                out.append(item)
            send_json(self, 200, {"projects": out})
        except Exception:
            log_server_error("projects: list failed")
            send_error(self, 500, "Could not load projects.")

    def do_POST(self):
        data = read_json(self)
        if data is None:
            send_error(self, 400, "Invalid JSON body.")
            return
        title = (data.get("title") or "").strip()
        if not title:
            send_error(self, 400, "Project title is required.")
            return
        try:
            total_budget = float(data.get("total_budget", 0))
        except (TypeError, ValueError):
            send_error(self, 400, "total_budget must be a number.")
            return
        if total_budget < 0:
            send_error(self, 400, "total_budget must be 0 or more.")
            return
        start_raw = data.get("start_date") or ""
        end_raw = data.get("end_date") or ""
        try:
            start_date = _parse_date(start_raw)
            end_date = _parse_date(end_raw)
        except (TypeError, ValueError):
            send_error(self, 400, "start_date and end_date must be YYYY-MM-DD.")
            return
        if end_date <= start_date:
            send_error(self, 400, "End date must be after start date.")
            return
        phases = data.get("phases") or []
        if not isinstance(phases, list) or not phases:
            send_error(self, 400, "At least one phase is required.")
            return
        if len(phases) > 10:
            send_error(self, 400, "At most 10 phases are allowed.")
            return
        clean_phases = []
        for i, ph in enumerate(phases):
            if not isinstance(ph, dict):
                send_error(self, 400, "Each phase must be an object.")
                return
            try:
                budget = float(ph.get("budget", 0))
                duration = int(ph.get("duration", 90))
            except (TypeError, ValueError):
                send_error(self, 400, "Phase budget/duration must be numbers.")
                return
            if budget < 0 or duration < 1:
                send_error(self, 400,
                           "Phase budget must be >= 0 and duration >= 1 day.")
                return
            clean_phases.append({
                "name": (ph.get("name") or f"Phase {i + 1}").strip() or f"Phase {i + 1}",
                "budget": budget,
                "duration": duration,
            })
        try:
            predicted = float(data.get("predicted_acceptance", 0) or 0)
        except (TypeError, ValueError):
            send_error(self, 400, "predicted_acceptance must be a number.")
            return
        warning = None
        total_phase_budget = sum(p["budget"] for p in clean_phases)
        if (total_budget > 0 and total_phase_budget > 0
                and abs(total_phase_budget - total_budget) > 1):
            warning = (f"Phase budgets total ${total_phase_budget:,.2f} but "
                       f"project total is ${total_budget:,.2f}. Consider adjusting.")
        try:
            db = get_db()
            project_id = store.add_project(
                db, title, data.get("abstract", "") or "",
                data.get("researcher_name", "") or "",
                data.get("institution", "") or "",
                total_budget, start_raw, end_raw, predicted)
            phase_start = start_date
            for ph in clean_phases:
                phase_end = phase_start + timedelta(days=ph["duration"] - 1)
                store.add_project_phase(
                    db, project_id, ph["name"], ph["budget"],
                    phase_start.strftime("%Y-%m-%d"),
                    phase_end.strftime("%Y-%m-%d"))
                phase_start = phase_end + timedelta(days=1)
        except Exception:
            log_server_error("projects: create failed")
            send_error(self, 500, "Could not create the project.")
            return
        send_json(self, 201, {"project_id": project_id, "warning": warning})

    def do_PUT(self):
        send_error(self, 405, "Method not allowed.")
