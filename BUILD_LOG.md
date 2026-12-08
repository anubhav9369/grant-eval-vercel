# Grant Evaluation — Vercel Build Log

- **Date:** 2026-12-08
- **Source:** `anubhav9369/Enhancing-Monitoring-and-Management-of-Research-Grants-Using-AI`
  (`app.py`, 40,820 bytes, read in full; models copied from `/tmp/grant-audit`),
  built with the user's explicit approval (2026-12-08 20:40 IST).
- **Plan followed:** `~/workspace/streamlit-to-vercel/audits/grant-eval.md` §7.
- **Status:** Built and verified locally (tests + `tsc` + `next build` +
  all 4 pages served 200 from the production build) and **pushed to
  GitHub** (`anubhav9369/grant-eval-vercel`, commit
  `689f0209510f0a9f8abc231299c69b48315253b1`, 34 files verified in the
  remote tree). **NOT deployed to Vercel** — the parent creates the
  Vercel project (see §5).

## 1. Files created

```
grant-eval-vercel/
├── app/
│   ├── layout.tsx          # metadata + nav (4 pages) + honest footer note
│   ├── globals.css         # light theme, same family as medisimple-vercel
│   ├── page.tsx            # redirects / → /predict
│   ├── predict/page.tsx    # Predict Acceptance + suggestions + suggested
│   │                       #   abstract + predict→setup prefill (sessionStorage)
│   ├── setup/page.tsx      # Project Setup: N phases (default 3 × 90d),
│   │                       #   budget-mismatch warning, projects list
│   ├── tracking/page.tsx   # Project Tracking: gauge, issues, update form
│   │                       #   (budget capped at phase remaining), history
│   ├── reports/page.tsx    # Reports: 4 metric cards, pie, bars, issues table
│   └── lib/
│       ├── api.ts          # types + fetch helpers + sessionStorage keys
│       └── charts.tsx      # hand-rolled SVG charts (bar, gauge, line,
│                           #   grouped bar, pie) — no plotly.js
├── api/
│   ├── predict.py          # POST /api/predict
│   ├── projects.py         # GET/POST /api/projects
│   ├── project.py          # GET /api/project?id=
│   ├── updates.py          # POST /api/updates
│   ├── reports.py          # GET /api/reports
│   ├── requirements.txt    # pinned (see §2)
│   ├── models/             # grant_acceptance_model.pkl (871,689 B),
│   │                       #   tfidf_vectorizer.pkl (39,172 B),
│   │                       #   feature_names.json (12,336 B)
│   └── _lib/
│       ├── scoring.py      # pure scoring fns, verbatim from app.py
│       ├── model.py        # lazy singleton loader
│       ├── db.py           # Turso HTTP client + SQLite fallback
│       ├── store.py        # CRUD, budget utilisation, issue rules
│       └── http.py         # read_json / send_json / send_error
├── tests/
│   ├── test_parity.py      # 20-case parity harness vs original app.py
│   └── test_smoke.py       # 22 smoke tests
├── package.json / tsconfig.json / next.config.js
├── vercel.json             # api/*.py maxDuration 60
├── .env.example            # TURSO_DATABASE_URL / TURSO_AUTH_TOKEN /
│                           #   LOCAL_DB_PATH — names + placeholders only
├── .gitignore / .vercelignore
├── README.md
└── BUILD_LOG.md            # this file
```

## 2. Decisions / deviations from the audit plan

- **Pinned pins (verified by test-load on Python 3.12.3 in this VM):**
  `scikit-learn==1.6.1`, `numpy==2.2.3`, `pandas==2.2.3`,
  `joblib==1.4.2` (scipy 1.18.1 resolves transitively). Both pickles load
  with **zero warnings**; `predict_proba` works; model is
  `RandomForestClassifier`, `n_features_in_=1001`, TF-IDF vocab 1000.
  First try (1.6.1) worked — no fallback to 1.5.x was needed.
- **DB: Turso via a minimal stdlib-urllib HTTP client** (`api/_lib/db.py`),
  not `libsql-client`: the protocol is small (POST `{url}/v2/pipeline`,
  `{"requests":[{"type":"execute","stmt":{"sql":…,"args":[…]}}]}`,
  `Authorization: Bearer …`), and a zero-dependency client keeps the
  bundle lean and is unit-testable against a fake server. The same
  `?`-placeholder SQL runs on both backends. **Unverified against a real
  Turso database** — none exists yet (see §5).
- **SQLite fallback kept** (`LOCAL_DB_PATH`, default `/tmp/grants.db`) so
  local dev, smoke tests and the parity harness run with no cloud DB.
- **No pandas in the request path:** `store.py` returns plain dicts via
  `sqlite3.Row` instead of `pd.read_sql` DataFrames. pandas stays pinned
  in `api/requirements.txt` per the audit plan (it is a scikit-learn
  ecosystem dependency and the audit's pin list), but nothing server-side
  imports it.
- **Charts are hand-rolled SVG** (`app/lib/charts.tsx`), not Recharts or
  Plotly.js: all 6 original charts reproduced from the same API JSON
  (contribution bar, budget gauge with 0–50 lightgray / 50–90 gray /
  90–100 red steps + 95 threshold line, progress line, allocated-vs-used
  grouped bar, status pie, utilisation-by-project bar, issues-by-type
  bar). Bundle stays small: first-load JS 87–98 kB per route.
- **API shape:** flat endpoints (`/api/project?id=`, `/api/updates`)
  instead of Vercel's bracket dynamic routes, to avoid relying on
  dynamic-file routing for Python functions.
- **Bit-exact parity fix found by the harness:** the original uses
  `np.exp` in the grants boost; an initial port using `math.exp`
  differed in the last bit on 1 of 20 cases (grants_boost
  `…77979` vs `…77978`). `scoring.py` now uses `np.exp` and all 20 cases
  match exactly.
- **Two test-expectation bugs fixed (tests, not code):** the abstract-
  quality unit test forgot the "methodology" keyword itself counts
  (5/40, not 4/40); the predict-handler smoke test used a shorter
  abstract than parity case 1, so its expected numbers were wrong.
- **Copy is honest throughout:** UI footer, `api/predict.py` header and
  README state TF-IDF + RandomForest + rule-based boosts, and explicitly
  say what the system is not (no SciBERT/XGBoost/SHAP/anomaly detection).
  Those names appear only in that corrective note, nowhere else.
- **Excluded:** `awards_full_data.csv` (39 MB, never read), `.DS_Store`,
  training script + heavy deps, Streamlit, Plotly server-side.

## 3. Test results (all local, 2026-12-08)

| Check | Result |
|---|---|
| `tests/test_parity.py` (20 cases) | **PASS 20/20 exact** — text_prob, pubs/grants/quality/funding boosts, final_prob, verdict, and (for LOW cases) missing keywords + suggested abstract all bit-identical to the original app.py code path run in-process. See table below. |
| `tests/test_smoke.py` (22 tests) | **PASS** — scoring units (funding buckets incl. all 5 boundaries, quality incl. 1.0 cap, verdict bands, missing keywords), store CRUD + status transitions + budget utilisation + all 3 issue rules + reports summary + schema migration columns, Turso client vs fake server (request shape, integer-as-string arg encoding, lastrowid, error raising), HTTP handlers over localhost (predict 200 with real model, LOW-case suggestions, 5× predict 400s + 405, projects create 201 + warning + sequential phase dates, update 400 over-budget + 201 active→completed, reports 200, project 404/400). |
| `python -m pytest tests/ -q` | **20 passed in 18.03 s** (2026-12-08; smoke suite grew to 22 tests on 2026-12-09 — see §6) |
| `python -m py_compile api/**/*.py tests/*.py` | PASS |
| `npx tsc --noEmit` | PASS |
| `npm run build` (Next 14.2.18) | PASS — `/` 87.3 kB, `/predict` 98.4 kB, `/reports` 90 kB, `/setup` 89.5 kB, `/tracking` 91.2 kB first load |
| `npx next start` + curl | PASS — `/predict`, `/setup`, `/tracking`, `/reports` all 200 with the correct headings in the HTML |
| Secret grep | PASS — no real keys/tokens/URLs; only env-var names, placeholders, and the words `token`/`Authorization` in the Turso client code itself |
| Forbidden-claims grep | PASS — SciBERT/XGBoost/SHAP/anomaly appear only in the corrective honest-architecture note |

### Parity table (original vs new — identical in every case)

| # | Case | text_prob | final_prob | Verdict |
|---|---|---|---|---|
| 1 | rich / pubs / 3 grants / 500k | 0.191664 | 0.681007 | HIGH |
| 2 | plain / no pubs / 0 grants / 50k | 0.228200 | 0.258200 | LOW |
| 3 | short abstract / no pubs / 0 grants / 20k | 0.226637 | 0.256637 | LOW |
| 4 | huge funding 5M / pubs / 10 grants | 0.189353 | 0.664374 | HIGH |
| 5 | funding boundary 99999 | 0.242758 | 0.523676 | MODERATE |
| 6 | funding boundary 100000 | 0.242758 | 0.563676 | MODERATE |
| 7 | funding boundary 299999 | 0.242758 | 0.387758 | LOW |
| 8 | funding boundary 300000 | 0.242758 | 0.417758 | MODERATE |
| 9 | funding boundary 799999 | 0.204356 | 0.712043 | HIGH |
| 10 | funding boundary 800000 | 0.204356 | 0.692043 | HIGH |
| 11 | funding boundary 1499999 | 0.204356 | 0.692043 | HIGH |
| 12 | funding boundary 1500000 | 0.204356 | 0.662043 | HIGH |
| 13 | empty abstract | 0.226637 | 0.296637 | LOW |
| 14 | empty prev title, rich abstract | 0.191664 | 0.666783 | HIGH |
| 15 | 100 grants (cap check) | 0.191664 | 0.721664 | HIGH |
| 16 | 1 grant | 0.236756 | 0.332675 | LOW |
| 17 | methodology only / no pubs / 0 grants | 0.238946 | 0.338946 | LOW |
| 18 | very long abstract (rich ×6) | 0.206803 | 0.704557 | HIGH |
| 19 | zero funding | 0.245353 | 0.275353 | LOW |
| 20 | unicode title/abstract | 0.228200 | 0.553080 | MODERATE |

**What was actually compared:** the live Streamlit app could NOT be
used — a fetch of `https://ai-grant-monitoring-system.streamlit.app/` on
2026-12-08 timed out (app asleep/slow), and a text fetch cannot submit
the prediction form anyway. The harness instead runs the **original
`app.py` code in-process** (streamlit + plotly stubbed, `init_db()` in a
scratch dir) and executes its prediction block verbatim against the
same inputs, comparing against the new `api/_lib/scoring.py` path. That
is the strongest comparison available without the live app, and it is
exact.

### Bundle size

Installed `site-packages` for the pinned API deps: **359 MB**
(sklearn 56 MB, numpy 43 MB, pandas 74 MB, scipy 109 MB, joblib
2.4 MB, rest transitive) + 908 KB of model files — well under Vercel's
**500 MB** Python limit. No streamlit/plotly/torch/xgboost.

## 4. What is still needed to deploy

1. **Create the Turso database** and set `TURSO_DATABASE_URL` +
   `TURSO_AUTH_TOKEN` in Vercel (see README §Deploy). No other env vars.
   (Done 2026-12-09 00:34 IST: fresh database `grant-eval`, both vars
   confirmed in Vercel production.)
2. **Create the Vercel project** from this repo (parent to do — not done
   here per instructions). (Done 2026-12-08: `grant-eval-vercel`,
   `prj_6z4mRRo35n8q7Waw2HAFYEV3Aqqm`.)
3. **Verify live, end-to-end:** one predict call + one full
   create-project → update → reports cycle against the deployed URL with
   the Turso vars set — this is the one path that could not be verified
   locally. (Done 2026-12-09 — see §6; predict was already verified
   live 2026-12-08.)
4. **Only then** update the portfolio link (currently the Streamlit URL)
   and correct its wording to TF-IDF + RandomForest (see README).
5. **Follow-ups (not blockers):** auth (the app is open to anyone with
   the URL, same as the Streamlit original); decide whether to keep the
   Streamlit app live as a fallback for a week after cutover.

## 5. What is unverified

- **Live Streamlit parity**: the live app was unreachable (fetch timed
  out 2026-12-08); parity is against the original code run locally,
  not against the deployed Streamlit instance.
- **Vercel deploy-time bundle size** (359 MB measured locally; Vercel's
  own packaging may differ slightly) and the `maxDuration: 60`
  behaviour (needs a Pro plan — Hobby caps at 10 s).
- **Cold-start latency** on Vercel (pandas + sklearn import ~1–3 s
  expected, not measured on the platform).

## 6. Turso failure 2026-12-09 — libsql:// URL (diagnosed, fixed, verified live)

**Symptom (2026-12-09 00:41 IST):** after the fresh `grant-eval`
database was created and both env vars were confirmed present in
Vercel production, every database endpoint returned 500 on the live
deployment (`dpl_4uSfqsEGeyeq69MXemJUV3Qfr5gL`): POST/GET
`/api/projects`, GET `/api/reports` — "Could not create the project" /
"Could not load projects." Predict (`/api/predict`, no DB use) kept
working, which pointed at the database layer, not the deploy.

**Root cause (confirmed, not guessed):** the Turso client in
`api/_lib/db.py` posted to `{TURSO_DATABASE_URL}/v2/pipeline`
verbatim via `urllib`. The real `TURSO_DATABASE_URL` is a `libsql://`
URL, and Python's urllib does not know the `libsql` scheme —
`urllib.request.urlopen` on a `libsql://` URL raises `URLError:
<urlopen error unknown url type: 'libsql'>` (verified locally).
Every Turso call failed before leaving the function, `init_schema`
never ran, and all CRUD 500'd. The local tests never caught it
because the fake Turso server used an `https://` URL. The Turso
credentials themselves were fine.

**Fix:** `TursoDB.__init__` now normalizes the URL via
`_normalize_turso_url()` — a leading `libsql://` is rewritten to
`https://` (trailing slash tolerated; an explicit `http(s)://` is
kept as-is). The `/v2/pipeline` endpoint is HTTPS on the same host,
so nothing else changes. Regression tests added in
`tests/test_smoke.py` (`test_libsql_url_rewritten_to_https`,
`test_libsql_url_without_trailing_slash`,
`test_explicit_https_url_unchanged`) assert the request goes to
`https://…/v2/pipeline` against the fake-server harness.

**Also added:** server-log-only error diagnostics — `log_server_error()`
in `api/_lib/http.py` prints the exception type/message + traceback
to stderr; all six 500 handlers (predict, project, projects ×2,
reports, updates) call it. Client error messages are unchanged and
still generic, so no internals leak to the client.

**Test results after the fix:** smoke tests **22/22 pass** (19
original + 3 new regression tests); `py_compile`, `tsc --noEmit`,
`npm run build` all pass. The parity test (20/20 on 2026-12-08)
could NOT be re-run in this session: re-cloning the original repo
to `/tmp/grant-audit` failed an execution-risk check, so the parity
run was stopped. The fix touches only `db.py` (URL normalization)
and error logging — `scoring.py` is untouched — so the recorded
20/20 parity result stands unaffected.

**Live verification (2026-12-09 01:25 IST, deployment
`dpl_7QNVWD3UDPkm2fbTtgCtUb4vgAiC`, commit `181fe94`, production):**
POST /api/projects → **201** `{"project_id": 1}` (project "Diag
Test 2", 1 phase, budget 1000); GET /api/projects → **200**, lists it
with its phase; GET /api/project?id=1 → **200**, budget used 0.0;
POST /api/updates (25%, $250) → **201** `{"ok": true, "status":
"active"}`; GET /api/reports → **200**, 1 project, total_used 250.0,
utilization 25.0%. Persistence is real Turso (create and reads
happened in separate serverless invocations). Vercel runtime logs
for the deployment show **0 × HTTP 500, 0 × `[server-error]`, 0 ×
"unknown url type"**. The test project "Diag Test 2" was left in the
live Turso database as proof of persistence.
