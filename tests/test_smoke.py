"""Smoke tests for the Grant Evaluation Vercel port. No network, no Turso.

Run:  .venv/bin/python -m pytest tests/test_smoke.py -q
   or .venv/bin/python tests/test_smoke.py
Covers: scoring functions (quality/funding/verdict/suggestions), DB CRUD
against the local SQLite fallback (incl. status transitions, budget
utilisation and all three issue rules), the Turso HTTP client against a
fake server (request shape + response decoding), and the HTTP handlers
over localhost (predict with the real loaded model, projects CRUD,
updates validation, reports, and 400/404 paths).
Live Turso calls are NOT tested here (no database exists yet).
"""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib import request as urlrequest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))

from _lib import db as dbmod  # noqa: E402
from _lib import store  # noqa: E402
from _lib.scoring import (  # noqa: E402
    calculate_abstract_quality,
    calculate_funding_appropriateness,
    get_missing_keywords,
    verdict_for,
)
from _lib.db import SQLiteDB, TursoDB  # noqa: E402

TMP = tempfile.mkdtemp(prefix="grant_smoke_")
DB_PATH = os.path.join(TMP, "grants.db")


def fresh_db():
    path = os.path.join(TMP, f"db_{fresh_db.n}.sqlite")
    fresh_db.n += 1
    d = SQLiteDB(path)
    d.init_schema()
    return d


fresh_db.n = 0


class ScoringTests(unittest.TestCase):
    def test_funding_buckets(self):
        self.assertEqual(calculate_funding_appropriateness(0, 0), 0.3)
        self.assertEqual(calculate_funding_appropriateness(99999, 0), 0.3)
        self.assertEqual(calculate_funding_appropriateness(100000, 0), 0.7)
        self.assertEqual(calculate_funding_appropriateness(299999, 0), 0.7)
        self.assertEqual(calculate_funding_appropriateness(300000, 0), 1.0)
        self.assertEqual(calculate_funding_appropriateness(799999, 0), 1.0)
        self.assertEqual(calculate_funding_appropriateness(800000, 0), 0.8)
        self.assertEqual(calculate_funding_appropriateness(1499999, 0), 0.8)
        self.assertEqual(calculate_funding_appropriateness(1500000, 0), 0.5)
        self.assertEqual(calculate_funding_appropriateness(9000000, 0), 0.5)

    def test_abstract_quality(self):
        self.assertEqual(calculate_abstract_quality(""), 0.0)
        # "innovative" (1) + "novel" (1) + "methodology" keyword (1)
        # + methodology regex "methodology" (2) = 5/40
        self.assertAlmostEqual(
            calculate_abstract_quality("innovative novel methodology"), 5 / 40)
        # capped at 1.0 for a keyword-stuffed abstract
        rich = ("innovative novel breakthrough advanced cutting-edge impact "
                "significant transformative rigorous systematic comprehensive "
                "validated framework approach strategy collaborative research "
                "theory supported funded conference division need 2025 "
                "methodology phase 1 step 2 team partnership")
        self.assertEqual(calculate_abstract_quality(rich), 1.0)

    def test_verdict_bands(self):
        self.assertEqual(verdict_for(0.80), "VERY HIGH")
        self.assertEqual(verdict_for(0.7999), "HIGH")
        self.assertEqual(verdict_for(0.65), "HIGH")
        self.assertEqual(verdict_for(0.6499), "MODERATE")
        self.assertEqual(verdict_for(0.40), "MODERATE")
        self.assertEqual(verdict_for(0.3999), "LOW")
        self.assertEqual(verdict_for(0.0), "LOW")
        self.assertEqual(verdict_for(1.0), "VERY HIGH")

    def test_missing_keywords(self):
        missing = get_missing_keywords(
            "innovative novel work", ["innovative", "novel", "impact"])
        self.assertEqual(missing, ["impact"])


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.db = fresh_db()

    def _project(self, budget=100000, start="2026-01-01", end="2027-01-01"):
        pid = store.add_project(self.db, "T", "abs", "R", "I", budget,
                                start, end, 0.5)
        ph1 = store.add_project_phase(self.db, pid, "Phase 1", 60000,
                                      "2026-01-01", "2026-06-30")
        ph2 = store.add_project_phase(self.db, pid, "Phase 2", 40000,
                                      "2026-07-01", "2026-12-31")
        return pid, ph1, ph2

    def test_crud_and_status_transitions(self):
        pid, ph1, _ = self._project()
        self.assertEqual(store.get_project(self.db, pid)["status"], "planning")
        store.add_project_update(self.db, pid, ph1, "started", 10, 1000)
        self.assertEqual(store.get_project(self.db, pid)["status"], "active")
        store.add_project_update(self.db, pid, ph1, "done", 100, 1000)
        self.assertEqual(store.get_project(self.db, pid)["status"], "completed")
        updates = store.get_project_updates(self.db, pid)
        self.assertEqual(len(updates), 2)
        self.assertEqual(updates[0]["phase_name"], "Phase 1")

    def test_budget_utilization(self):
        pid, ph1, ph2 = self._project()
        store.add_project_update(self.db, pid, ph1, "u1", 50, 30000)
        store.add_project_update(self.db, pid, ph2, "u2", 20, 10000)
        info = store.get_budget_utilization(self.db, pid)
        self.assertEqual(info["total_used"], 40000)
        self.assertEqual(info["remaining"], 60000)
        self.assertAlmostEqual(info["utilization_percent"], 40.0)
        by_phase = {p["phase_name"]: p for p in info["by_phase"]}
        self.assertEqual(by_phase["Phase 1"]["used"], 30000)
        self.assertEqual(by_phase["Phase 2"]["used"], 10000)
        # unknown project -> zeros, like the original
        self.assertEqual(
            store.get_budget_utilization(self.db, 999)["total_budget"], 0)

    def test_issue_budget_rules(self):
        pid, ph1, _ = self._project(budget=10000)
        store.add_project_update(self.db, pid, ph1, "u", 50, 9500)
        issues = store.detect_project_issues(self.db, pid)
        self.assertTrue(any(i["type"] == "budget" and i["severity"] == "medium"
                            for i in issues))
        store.add_project_update(self.db, pid, ph1, "u2", 60, 1000)
        issues = store.detect_project_issues(self.db, pid)
        self.assertTrue(any(i["type"] == "budget" and i["severity"] == "high"
                            for i in issues))

    def test_issue_schedule_and_stale(self):
        # active + past end date -> high schedule issue
        pid, ph1, _ = self._project(start="2025-01-01", end="2025-06-01")
        store.add_project_update(self.db, pid, ph1, "u", 10, 0)
        issues = store.detect_project_issues(self.db, pid)
        self.assertTrue(any(i["type"] == "schedule" and i["severity"] == "high"
                            for i in issues))
        # stale update: backdate the update 40 days
        self.db.execute_write(
            "UPDATE project_updates SET update_date = "
            "datetime('now', '-40 days') WHERE project_id = ?", (pid,))
        issues = store.detect_project_issues(self.db, pid)
        self.assertTrue(any(i["type"] == "update" and i["severity"] == "medium"
                            for i in issues))
        # planning project with a near end date -> NO schedule issue
        pid2, _, _ = self._project(start="2026-01-01", end="2026-12-20")
        self.assertEqual(
            [i for i in store.detect_project_issues(self.db, pid2)
             if i["type"] == "schedule"], [])

    def test_reports_summary(self):
        pid, ph1, _ = self._project()
        store.add_project_update(self.db, pid, ph1, "u", 30, 5000)
        summary = store.reports_summary(self.db)
        self.assertEqual(summary["total_projects"], 1)
        self.assertEqual(summary["active_projects"], 1)
        self.assertEqual(summary["completed_projects"], 0)
        self.assertAlmostEqual(summary["total_utilization_percent"], 5.0)
        self.assertEqual(summary["status_counts"], {"active": 1})

    def test_schema_migration_columns(self):
        cols = self.db.table_columns("projects")
        for col in ("researcher_name", "institution", "predicted_acceptance"):
            self.assertIn(col, cols)


class FakeTursoResponse:
    def __init__(self, payload):
        self._payload = json.dumps(payload).encode()

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TursoClientTests(unittest.TestCase):
    def test_select_decode_and_request_shape(self):
        seen = {}

        def fake_opener(req, timeout=None):
            seen["url"] = req.full_url
            seen["auth"] = req.get_header("Authorization")
            seen["body"] = json.loads(req.data.decode())
            payload = {"results": [{
                "type": "ok",
                "response": {"type": "execute", "result": {
                    "cols": [{"name": "id"}, {"name": "title"}],
                    "rows": [[{"type": "integer", "value": "3"},
                              {"type": "text", "value": "T"}]],
                    "affected_row_count": 0,
                    "last_insert_rowid": "0",
                }},
            }]}
            return FakeTursoResponse(payload)

        client = TursoDB("https://example.turso.io", "tok123", opener=fake_opener)
        rows = client.execute("SELECT * FROM projects WHERE id = ?", (3,))
        self.assertEqual(rows, [{"id": 3, "title": "T"}])
        self.assertEqual(seen["url"], "https://example.turso.io/v2/pipeline")
        self.assertEqual(seen["auth"], "Bearer tok123")
        stmt = seen["body"]["requests"][0]["stmt"]
        self.assertEqual(stmt["sql"], "SELECT * FROM projects WHERE id = ?")
        # libsql protocol: integers are encoded as strings
        self.assertEqual(stmt["args"], [{"type": "integer", "value": "3"}])

    def test_write_returns_lastrowid_and_arg_types(self):
        def fake_opener(req, timeout=None):
            body = json.loads(req.data.decode())
            args = body["requests"][0]["stmt"]["args"]
            self.assertEqual(args, [
                {"type": "text", "value": "T"},
                {"type": "float", "value": 12.5},
                {"type": "null"},
            ])
            payload = {"results": [{
                "type": "ok",
                "response": {"type": "execute", "result": {
                    "cols": [], "rows": [],
                    "affected_row_count": 1,
                    "last_insert_rowid": "7",
                }},
            }]}
            return FakeTursoResponse(payload)

        client = TursoDB("https://example.turso.io/", "tok", opener=fake_opener)
        res = client.execute_write(
            "INSERT INTO projects (title, total_budget, abstract) VALUES (?, ?, ?)",
            ("T", 12.5, None))
        self.assertEqual(res, {"affected": 1, "lastrowid": 7})

    def test_turso_error_raises(self):
        def fake_opener(req, timeout=None):
            payload = {"results": [{"type": "error", "error": {
                "message": "no such table: projects", "code": "SQLITE_ERROR"}}]}
            return FakeTursoResponse(payload)

        client = TursoDB("https://example.turso.io", "tok", opener=fake_opener)
        with self.assertRaises(RuntimeError):
            client.execute("SELECT * FROM projects")

    def test_libsql_url_rewritten_to_https(self):
        """Regression test (2026-12-09): TURSO_DATABASE_URL is a
        libsql:// URL, which urllib cannot open at all (URLError:
        unknown url type: 'libsql'). The client must rewrite it to
        https:// before posting to /v2/pipeline."""
        seen = {}

        def fake_opener(req, timeout=None):
            seen["url"] = req.full_url
            payload = {"results": [{
                "type": "ok",
                "response": {"type": "execute", "result": {
                    "cols": [], "rows": [],
                    "affected_row_count": 0,
                    "last_insert_rowid": "0",
                }},
            }]}
            return FakeTursoResponse(payload)

        client = TursoDB(
            "libsql://grant-eval-anubhav-verma.turso.io/",
            "tok", opener=fake_opener)
        client.execute("SELECT 1")
        self.assertEqual(
            seen["url"],
            "https://grant-eval-anubhav-verma.turso.io/v2/pipeline")

    def test_libsql_url_without_trailing_slash(self):
        seen = {}

        def fake_opener(req, timeout=None):
            seen["url"] = req.full_url
            payload = {"results": [{
                "type": "ok",
                "response": {"type": "execute", "result": {
                    "cols": [], "rows": [],
                    "affected_row_count": 0,
                    "last_insert_rowid": "0",
                }},
            }]}
            return FakeTursoResponse(payload)

        client = TursoDB(
            "libsql://grant-eval-anubhav-verma.turso.io",
            "tok", opener=fake_opener)
        client.execute("SELECT 1")
        self.assertEqual(
            seen["url"],
            "https://grant-eval-anubhav-verma.turso.io/v2/pipeline")

    def test_explicit_https_url_unchanged(self):
        seen = {}

        def fake_opener(req, timeout=None):
            seen["url"] = req.full_url
            payload = {"results": [{
                "type": "ok",
                "response": {"type": "execute", "result": {
                    "cols": [], "rows": [],
                    "affected_row_count": 0,
                    "last_insert_rowid": "0",
                }},
            }]}
            return FakeTursoResponse(payload)

        client = TursoDB(
            "https://example.turso.io", "tok", opener=fake_opener)
        client.execute("SELECT 1")
        self.assertEqual(seen["url"], "https://example.turso.io/v2/pipeline")


# ---------------------------------------------------------------------------
# HTTP handlers over localhost.
# ---------------------------------------------------------------------------
import predict as predict_handler  # noqa: E402
import project as project_handler  # noqa: E402
import projects as projects_handler  # noqa: E402
import reports as reports_handler  # noqa: E402
import updates as updates_handler  # noqa: E402


def _make_server(handler_cls):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def _call(method, url, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urlrequest.Request(url, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urlrequest.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urlrequest.HTTPError as e:
        return e.code, json.loads(e.read().decode())


class HandlerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["LOCAL_DB_PATH"] = os.path.join(TMP, "http.db")
        if os.path.exists(os.environ["LOCAL_DB_PATH"]):
            os.remove(os.environ["LOCAL_DB_PATH"])
        dbmod.reset_db_cache()
        cls.servers = {}
        for name, handler in [
            ("predict", predict_handler.handler),
            ("projects", projects_handler.handler),
            ("project", project_handler.handler),
            ("updates", updates_handler.handler),
            ("reports", reports_handler.handler),
        ]:
            server, base = _make_server(handler)
            cls.servers[name] = (server, base)

    @classmethod
    def tearDownClass(cls):
        for server, _ in cls.servers.values():
            server.shutdown()
            server.server_close()

    def _url(self, name, path=""):
        return self.servers[name][1] + path

    def test_predict_real_model(self):
        # Same inputs as parity case 1 — expected numbers come from the
        # parity harness run (20/20 exact match against the original).
        status, body = _call("POST", self._url("predict"), {
            "curr_title": "Machine learning for climate prediction",
            "abstract": ("This innovative novel research proposes a "
                "transformative collaborative framework for climate "
                "modelling. Our rigorous systematic methodology uses "
                "validated benchmarks and a comprehensive evaluation "
                "strategy. Phase 1 designs the model, step 2 validates "
                "it against observations, and the team partnership "
                "brings significant impact. The approach is advanced "
                "and cutting-edge, with breakthrough potential for the "
                "field."),
            "prev_title": "Deep learning for weather forecasting",
            "previous_publications": "Yes",
            "successful_grants": 3,
            "funding_amount": 500000,
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["verdict"], "HIGH")
        self.assertAlmostEqual(body["final_prob"], 0.681007, places=5)
        self.assertAlmostEqual(body["text_prob"], 0.191664, places=5)
        self.assertIn("contributions_pct", body)
        self.assertIsNone(body["suggested_abstract"])

    def test_predict_low_returns_suggestions(self):
        status, body = _call("POST", self._url("predict"), {
            "curr_title": "Rainfall trends in northern India",
            "abstract": "We study rainfall patterns in the region.",
            "previous_publications": "No",
            "successful_grants": 0,
            "funding_amount": 50000,
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["verdict"], "LOW")
        self.assertTrue(body["improvement_points"])
        self.assertIsNotNone(body["suggested_abstract"])
        self.assertIn("Rainfall trends", body["suggested_abstract"])

    def test_predict_validation(self):
        for payload, why in [
            ({"curr_title": "   "}, "empty title"),
            ({"curr_title": "T", "previous_publications": "Maybe"},
             "bad pubs value"),
            ({"curr_title": "T", "successful_grants": -1}, "negative grants"),
            ({"curr_title": "T", "successful_grants": 101}, "grants > 100"),
            ({"curr_title": "T", "funding_amount": -5}, "negative funding"),
        ]:
            status, body = _call("POST", self._url("predict"), payload)
            self.assertEqual(status, 400, (why, body))
            self.assertIn("error", body)
        status, _ = _call("GET", self._url("predict"))
        self.assertEqual(status, 405)

    def test_projects_crud_flow(self):
        # create: phase budgets != total -> 201 + warning (not blocked)
        status, body = _call("POST", self._url("projects"), {
            "title": "HTTP project",
            "abstract": "abs",
            "researcher_name": "R",
            "institution": "I",
            "total_budget": 100000,
            "start_date": "2026-01-01",
            "end_date": "2027-01-01",
            "predicted_acceptance": 0.68,
            "phases": [
                {"name": "Phase 1", "budget": 60000, "duration": 180},
                {"name": "Phase 2", "budget": 30000, "duration": 180},
            ],
        })
        self.assertEqual(status, 201, body)
        self.assertIsNotNone(body["warning"])
        pid = body["project_id"]

        status, body = _call("GET", self._url("projects"))
        self.assertEqual(status, 200)
        created = next(p for p in body["projects"] if p["id"] == pid)
        self.assertEqual(len(created["phases"]), 2)
        # phase dates are sequential: P1 2026-01-01..2026-06-29, P2 starts next day
        self.assertEqual(created["phases"][0]["start_date"], "2026-01-01")
        self.assertEqual(created["phases"][1]["start_date"], "2026-06-30")

        status, body = _call("GET", self._url("project", f"?id={pid}"))
        self.assertEqual(status, 200)
        self.assertEqual(body["project"]["title"], "HTTP project")
        self.assertEqual(body["budget"]["utilization_percent"], 0)
        self.assertEqual(body["issues"], [])

        # update: 50% progress -> status active; budget cap enforced
        ph1 = created["phases"][0]["id"]
        status, body = _call("POST", self._url("updates"), {
            "project_id": pid, "phase_id": ph1,
            "update_text": "half done", "progress_percentage": 50,
            "budget_used": 70000,  # over the 60000 remaining -> 400
        })
        self.assertEqual(status, 400, body)
        status, body = _call("POST", self._url("updates"), {
            "project_id": pid, "phase_id": ph1,
            "update_text": "half done", "progress_percentage": 50,
            "budget_used": 30000,
        })
        self.assertEqual(status, 201, body)
        self.assertEqual(body["status"], "active")
        status, body = _call("POST", self._url("updates"), {
            "project_id": pid, "phase_id": ph1,
            "update_text": "done", "progress_percentage": 100,
            "budget_used": 10000,
        })
        self.assertEqual(status, 201, body)
        self.assertEqual(body["status"], "completed")

        status, body = _call("GET", self._url("reports"))
        self.assertEqual(status, 200)
        self.assertGreaterEqual(body["total_projects"], 1)
        self.assertGreaterEqual(body["completed_projects"], 1)

    def test_projects_validation(self):
        base = {
            "title": "T", "total_budget": 1000,
            "start_date": "2026-01-01", "end_date": "2027-01-01",
            "phases": [{"name": "P1", "budget": 1000, "duration": 90}],
        }
        for patch, why in [
            ({"title": "  "}, "empty title"),
            ({"end_date": "2026-01-01"}, "end == start"),
            ({"phases": []}, "no phases"),
            ({"total_budget": -1}, "negative budget"),
        ]:
            payload = dict(base, **patch)
            status, body = _call("POST", self._url("projects"), payload)
            self.assertEqual(status, 400, (why, body))

    def test_project_not_found(self):
        status, body = _call("GET", self._url("project", "?id=999999"))
        self.assertEqual(status, 404)
        status, body = _call("GET", self._url("project", "?id=abc"))
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
