# Grant Evaluation & Monitoring System — on Vercel

Predict research-grant acceptance, then set up and track funded projects.
Next.js 14 frontend + Vercel Python serverless API, with Turso (libSQL)
as the hosted database.

Ported from the Streamlit app
[`ai-grant-monitoring-system.streamlit.app`](https://ai-grant-monitoring-system.streamlit.app/)
(source repo: `anubhav9369/Enhancing-Monitoring-and-Management-of-Research-Grants-Using-AI`,
`app.py`, commit `00565bd` at audit time). The port follows the audit at
`~/workspace/streamlit-to-vercel/audits/grant-eval.md` §7.

## Honest architecture note — read this first

The original README and portfolio describe this system as
"SciBERT embeddings + XGBoost + SHAP + anomaly detection". **That is not
what the shipped app does, and this port does not repeat the claim.**

What actually runs — in the original and here:

- **TF-IDF vectorizer** (1,000 features) + **scikit-learn
  RandomForestClassifier** (`predict_proba`) on the proposal text, with a
  hardcoded `duration_days = 365` numeric feature.
- **Hand-written heuristic boosts** on top of the model score: +0.15 for
  previous publications, +0.1·(1−e^(−0.3·grants)) for prior successful
  grants, +0.2·abstract-quality (keyword-count score), +0.1·funding-fit
  (piecewise amount bucket). Final probability clipped to [0, 1].
- Verdict bands: ≥0.80 VERY HIGH, ≥0.65 HIGH, ≥0.40 MODERATE, else LOW.
- The "explanation" is a breakdown of the base score plus each boost — a
  bar chart of five numbers, **not SHAP**.
- Project issues are **rule-based flags** (overdue / budget >90% / >100% /
  no update in >30 days). There is **no anomaly-detection model**, no
  admin panel, and no email alerts.

The training script that produced the shipped RandomForest was never
committed, so the model's accuracy and training data cannot be verified
from the repo. The `.pkl` files are carried over as opaque artefacts and
validated by the parity harness (`tests/test_parity.py`: 20/20 exact
matches against the original code — see BUILD_LOG.md).

## What is here

```
grant-eval-vercel/
├── app/                  # Next.js 14 App Router (TypeScript)
│   ├── predict/page.tsx  # Predict Acceptance (form → result, boosts,
│   │                     #   suggestions + editable suggested abstract)
│   ├── setup/page.tsx    # Project Setup (create project + N phases,
│   │                     #   existing projects list)
│   ├── tracking/page.tsx # Project Tracking (details, gauge, issues,
│   │                     #   progress updates, progress history)
│   ├── reports/page.tsx  # Reports (4 metric cards, status pie,
│   │                     #   utilisation bar, issues table + chart)
│   └── lib/              # api.ts (types + fetch helpers), charts.tsx
│                         #   (hand-rolled SVG charts — no plotly.js)
├── api/                  # Vercel Python serverless functions
│   ├── predict.py        # POST /api/predict
│   ├── projects.py       # GET/POST /api/projects
│   ├── project.py        # GET /api/project?id=
│   ├── updates.py        # POST /api/updates
│   ├── reports.py        # GET /api/reports
│   ├── requirements.txt  # pinned: numpy, pandas, scikit-learn, joblib
│   ├── models/           # grant_acceptance_model.pkl (852 KiB),
│   │                     #   tfidf_vectorizer.pkl (38 KiB),
│   │                     #   feature_names.json (12 KiB)
│   └── _lib/
│       ├── scoring.py    # pure scoring functions, verbatim from app.py
│       ├── model.py      # lazy singleton model/vectorizer loader
│       ├── db.py         # Turso HTTP client + local SQLite fallback
│       └── store.py      # project/phase/update CRUD, budget, issues
├── tests/
│   ├── test_parity.py    # 20-case parity harness vs original app.py
│   └── test_smoke.py     # 22 smoke tests (scoring, store, Turso
│                         #   client vs fake server, HTTP handlers)
├── vercel.json           # api/*.py maxDuration 60
└── .env.example          # env var names + placeholders only
```

Excluded from the deploy on purpose: `awards_full_data.csv` (39 MB, never
read at runtime), the training script's heavy deps (torch, transformers,
xgboost, shap), Streamlit, and Plotly (charts render client-side as SVG).

## Deploy

1. **Create the Turso database** (free tier) at
   [turso.tech](https://turso.tech): `turso db create grant-eval`, then
   `turso db show grant-eval --url` and
   `turso db tokens create grant-eval`.
2. **Create the Vercel project** from this repo (import on
   [vercel.com](https://vercel.com/new) or `vercel deploy`).
3. **Set environment variables** in Vercel → Project Settings →
   Environment Variables (Production + Preview):
   - `TURSO_DATABASE_URL` — e.g. `https://grant-eval-<user>.turso.io`
   - `TURSO_AUTH_TOKEN` — the token from step 1
4. Deploy. The API creates the three tables (`projects`,
   `project_phases`, `project_updates`) on first use.

No other env vars are needed. There are no secrets in this repo — only
the variable *names* above.

## Local development

```bash
# Frontend
npm install
npm run dev          # http://localhost:3000

# API + tests (Python 3.12)
python3 -m venv .venv
.venv/bin/pip install -r api/requirements.txt pytest
.venv/bin/python -m pytest tests/ -q
```

Without `TURSO_DATABASE_URL` set, the API uses a local SQLite file
(`LOCAL_DB_PATH`, default `/tmp/grants.db`), so local dev and tests work
with no cloud database. To test against Turso locally, set
`TURSO_DATABASE_URL` and `TURSO_AUTH_TOKEN` in a local `.env` (never
commit it) and run the API handlers directly.

## API

| Endpoint | Method | Description |
|---|---|---|
| `/api/predict` | POST | `{curr_title, abstract, prev_title, previous_publications ("Yes"/"No"), successful_grants (0–100), funding_amount, researcher_name?, institution?}` → `{text_prob, boosts{…}, boost_total, final_prob, verdict, contributions_pct, missing_keywords, improvement_points, quick_wins, suggested_abstract}` (suggestion fields are populated only when `final_prob < 0.40`) |
| `/api/projects` | GET | `{projects: […]}` — each project with its `phases` |
| `/api/projects` | POST | Create project + phases. Title required; end date must be after start date; a warning (not an error) is returned when phase budgets ≠ total budget. Phase dates are sequential from the project start date. → `{project_id, warning}` |
| `/api/project?id=` | GET | `{project, phases, updates, budget, issues}` |
| `/api/updates` | POST | Add a progress update. Update text required; progress 0–100; `budget_used` capped at the phase's remaining budget. Status becomes `active` on progress > 0, `completed` at 100%. → `{ok, status}` |
| `/api/reports` | GET | `{total_projects, active_projects, completed_projects, total_budget, total_used, total_utilization_percent, status_counts, budget_by_project, issues, issues_by_type}` |

Validation failures return 400 with `{"error": "…"}`; unknown project
returns 404.

## Tests

```bash
.venv/bin/python -m pytest tests/ -q   # 23 tests (22 smoke + 1 parity)
.venv/bin/python tests/test_parity.py  # parity table on its own
npx tsc --noEmit
npm run build
```

## Known limitations

- **Turso path verified live 2026-12-09** (see BUILD_LOG §6): create →
  list → update → reports cycle works against the deployed URL with a
  real Turso database (`grant-eval`). One fix was needed first: the
  Turso client rewrites a `libsql://` database URL to `https://`
  before posting to `/v2/pipeline`, because Python's urllib cannot
  open a `libsql://` URL at all. Server errors are now also logged
  with a traceback to stderr (server logs only; client messages stay
  generic).
- **No auth.** Like the original Streamlit app, anyone with the URL can
  read and write projects. Add auth before sharing the link widely.
- **Shared data.** All visitors share one Turso database (same as the
  original, where all visitors shared one `grants.db` on the container).
  Data created on Streamlit does not carry over — start fresh.
- **Cold starts.** Importing pandas + scikit-learn takes ~1–3 s on a
  cold serverless invocation; the model itself is <1 MB and loads fast.
- **Duration is still hardcoded to 365 days.** The original form has no
  duration input; the port preserves that for parity. Adding a real
  duration input is a product decision, not a bug fix.
