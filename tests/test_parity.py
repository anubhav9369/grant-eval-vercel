"""Parity harness: original Streamlit app.py vs the new Vercel API code.

What is compared
----------------
The live Streamlit app (https://ai-grant-monitoring-system.streamlit.app/)
could NOT be used: a fetch attempt on 2026-12-08 timed out (app asleep /
slow), and a text fetch cannot submit the prediction form anyway. So the
comparison is against the ORIGINAL CODE, run in-process: app.py is imported
with a stubbed ``streamlit`` module (no Streamlit server, no UI), and the
prediction block is executed exactly as written in app.py — same loaded
model/vectorizer objects, same combined_text, same hstack(duration=365),
same predict_proba call, same boost arithmetic — while the new code path
(api/_lib/scoring.predict) runs the same inputs through its own load of
the same .pkl files. If the port is verbatim, every number must match
exactly (bit-for-bit: same pickle bytes, same float ops).

Run:  .venv/bin/python tests/test_parity.py
  (also runnable under pytest: .venv/bin/python -m pytest tests/test_parity.py -q)

The harness prints a per-case table (text_prob, each boost, final_prob,
verdict, and whether the low-probability suggestion output matches) and
exits non-zero on any mismatch.
"""
import importlib.util
import math
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))

import numpy as np  # noqa: E402

from _lib.model import load_resources  # noqa: E402
from _lib.scoring import predict as new_predict  # noqa: E402

# ---------------------------------------------------------------------------
# Stub `streamlit` so app.py can be imported without a Streamlit server.
# ---------------------------------------------------------------------------


class _Stub:
    """Any Streamlit call returns a sensible default; usable as a context
    manager (st.form / st.expander / st.columns) and chainable."""

    def __init__(self, value=None):
        self._value = value

    def __call__(self, *args, **kwargs):
        if "value" in kwargs:
            return kwargs["value"]
        if "options" in kwargs:
            opts = kwargs["options"]
            return opts[kwargs.get("index", 0)]
        return _Stub()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __getattr__(self, name):
        if name == "columns":
            return lambda n: [_Stub() for _ in range(n)]
        if name == "form":
            return lambda *a, **k: _Stub()
        if name == "expander":
            return lambda *a, **k: _Stub()
        if name == "cache_resource":
            return lambda fn: fn
        if name == "sidebar":
            return _Stub()
        if name == "session_state":
            return _SESSION_STATE
        return _Stub()

    def __iter__(self):
        return iter(())

    def __bool__(self):
        return False


class _SessionState(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name)

    def __setattr__(self, name, value):
        self[name] = value


_SESSION_STATE = _SessionState()


def _load_original_app():
    """Import /tmp/grant-audit/app.py with stubbed streamlit.

    Copies app.py + models/ to a scratch dir first so the read-only audit
    clone is never written to (app.py's init_db() creates grants.db in cwd).
    """
    scratch = tempfile.mkdtemp(prefix="parity_orig_")
    shutil.copy("/tmp/grant-audit/app.py", os.path.join(scratch, "app.py"))
    shutil.copytree("/tmp/grant-audit/models",
                    os.path.join(scratch, "models"))
    stub = _Stub()
    stub.session_state = _SESSION_STATE
    sys.modules["streamlit"] = stub
    # app.py also imports plotly.express / plotly.graph_objects at module
    # level (only used inside page code, never at import time), so stub
    # those too rather than installing plotly as a test dependency.
    import types
    for _name in ("plotly", "plotly.express", "plotly.graph_objects"):
        _m = types.ModuleType(_name)
        _m.__getattr__ = lambda _n: _Stub()  # noqa: B023
        sys.modules[_name] = _m
    spec = importlib.util.spec_from_file_location(
        "orig_app", os.path.join(scratch, "app.py"))
    mod = importlib.util.module_from_spec(spec)
    old_cwd = os.getcwd()
    os.chdir(scratch)
    try:
        spec.loader.exec_module(mod)
    finally:
        os.chdir(old_cwd)
    return mod


def original_predict(mod, curr_title, abstract, prev_title,
                     previous_publications, successful_grants, funding_amount):
    """The prediction block of app.py, executed verbatim (same variable
    names, same order of operations), using the original module's own
    loaded model / vectorizer / feature_names."""
    combined_text = f"{curr_title}. {abstract}. {prev_title}"
    X_text = mod.vectorizer.transform([combined_text])
    if mod.feature_names and 'numerical_features' in mod.feature_names:
        numerical_features = mod.feature_names['numerical_features']
        numerical_vector = np.zeros((1, len(numerical_features)))
        if 'duration_days' in numerical_features:
            numerical_vector[0, numerical_features.index('duration_days')] = 365
        X = np.hstack((X_text.toarray(), numerical_vector))
    else:
        X = X_text
    try:
        text_prob = mod.model.predict_proba(X)[0][1]
    except Exception:
        X_arr = X.toarray() if hasattr(X, "toarray") else np.asarray(X)
        text_prob = mod.model.predict_proba(X_arr)[0][1]

    abstract_quality = mod.calculate_abstract_quality(combined_text)
    funding_appropriateness = mod.calculate_funding_appropriateness(
        funding_amount, len(abstract))
    has_pubs = (previous_publications == "Yes")

    boost = 0.0
    if has_pubs:
        boost += 0.15
    if successful_grants > 0:
        boost += 0.1 * (1 - np.exp(-0.3 * successful_grants))
    boost += 0.2 * abstract_quality
    boost += 0.1 * funding_appropriateness

    final_prob = max(0.0, min(1.0, text_prob + boost))

    if final_prob >= 0.8:
        verdict = "VERY HIGH"
    elif final_prob >= 0.65:
        verdict = "HIGH"
    elif final_prob >= 0.4:
        verdict = "MODERATE"
    else:
        verdict = "LOW"

    out = {
        "text_prob": float(text_prob),
        "abstract_quality": float(abstract_quality),
        "funding_appropriateness": float(funding_appropriateness),
        "pubs_boost": 0.15 if has_pubs else 0.0,
        "grants_boost": float(0.1 * (1 - np.exp(-0.3 * successful_grants)))
        if successful_grants > 0 else 0.0,
        "quality_boost": float(0.2 * abstract_quality),
        "funding_boost": float(0.1 * funding_appropriateness),
        "final_prob": float(final_prob),
        "verdict": verdict,
    }
    if final_prob < 0.40:
        important_keywords = [
            "innovative", "novel", "collaborative", "methodology", "impact",
            "framework", "validated", "rigorous", "systematic", "transformative",
            "approach", "strategy", "evaluation", "dissemination", "benchmarks",
        ]
        missing = mod.get_missing_keywords(combined_text, important_keywords)
        out["missing_keywords"] = missing
        out["suggested_abstract"] = mod.generate_suggested_abstract(
            abstract, curr_title, missing, has_pubs)
    return out


# ---------------------------------------------------------------------------
# 20 fixed cases: varied titles/abstracts/funding/pubs/grants + edge cases.
# ---------------------------------------------------------------------------
ABS_RICH = (
    "This innovative novel research proposes a transformative collaborative "
    "framework for climate modelling. Our rigorous systematic methodology "
    "uses validated benchmarks and a comprehensive evaluation strategy. "
    "Phase 1 designs the model, step 2 validates it against observations, "
    "and the team partnership brings significant impact. The approach is "
    "advanced and cutting-edge, with breakthrough potential for the field."
)
ABS_PLAIN = (
    "We study rainfall patterns in the region using data collected over "
    "several years. The work looks at trends and tries to describe them."
)
ABS_SHORT = "Study of soil."
ABS_METHOD = (
    "First we collect samples, second we analyse them, third we report. "
    "The methodology follows a clear approach with a defined framework "
    "and strategy for evaluation."
)

CASES = [
    # (label, curr_title, abstract, prev_title, pubs, grants, funding)
    ("rich / pubs / 3 grants / 500k",
     "Machine learning for climate prediction", ABS_RICH,
     "Deep learning for weather forecasting", "Yes", 3, 500000),
    ("plain / no pubs / 0 grants / 50k",
     "Rainfall trends in northern India", ABS_PLAIN, "", "No", 0, 50000),
    ("short abstract / no pubs / 0 grants / 20k",
     "Soil study", ABS_SHORT, "", "No", 0, 20000),
    ("huge funding 5M / pubs / 10 grants",
     "Quantum sensors for geodesy", ABS_RICH,
     "Quantum metrology with trapped ions", "Yes", 10, 5000000),
    ("funding boundary 99999",
     "Novel catalysts for green hydrogen", ABS_METHOD,
     "Catalyst design for fuel cells", "Yes", 1, 99999),
    ("funding boundary 100000",
     "Novel catalysts for green hydrogen", ABS_METHOD,
     "Catalyst design for fuel cells", "Yes", 1, 100000),
    ("funding boundary 299999",
     "Novel catalysts for green hydrogen", ABS_METHOD,
     "Catalyst design for fuel cells", "No", 0, 299999),
    ("funding boundary 300000",
     "Novel catalysts for green hydrogen", ABS_METHOD,
     "Catalyst design for fuel cells", "No", 0, 300000),
    ("funding boundary 799999",
     "AI for drug discovery", ABS_RICH, "ML for protein folding",
     "Yes", 5, 799999),
    ("funding boundary 800000",
     "AI for drug discovery", ABS_RICH, "ML for protein folding",
     "Yes", 5, 800000),
    ("funding boundary 1499999",
     "AI for drug discovery", ABS_RICH, "ML for protein folding",
     "Yes", 5, 1499999),
    ("funding boundary 1500000",
     "AI for drug discovery", ABS_RICH, "ML for protein folding",
     "Yes", 5, 1500000),
    ("empty abstract",
     "Untitled exploration of ocean currents", "", "", "No", 0, 250000),
    ("empty prev title, rich abstract",
     "Transformative framework for flood forecasting", ABS_RICH, "",
     "Yes", 2, 450000),
    ("100 grants (cap check)",
     "Long-term study of monsoon variability", ABS_RICH,
     "Monsoon onset prediction", "Yes", 100, 700000),
    ("1 grant",
     "Low-cost water purification", ABS_PLAIN,
     "Filtration with local materials", "No", 1, 120000),
    ("methodology only / no pubs / 0 grants",
     "Evaluating teaching methods in rural schools", ABS_METHOD, "",
     "No", 0, 80000),
    ("very long abstract (rich x6)",
     "Scalable quantum error correction", ABS_RICH * 6,
     "Surface codes with biased noise", "Yes", 7, 1200000),
    ("zero funding",
     "Community health survey", ABS_PLAIN, "", "No", 0, 0),
    ("unicode title/abstract",
     "Étude des récifs coralliens — novel methods", ABS_PLAIN,
     "Coral bleaching observations", "Yes", 4, 350000),
]

FLOAT_FIELDS = ["text_prob", "abstract_quality", "funding_appropriateness",
                "pubs_boost", "grants_boost", "quality_boost",
                "funding_boost", "final_prob"]


def run_parity():
    orig = _load_original_app()
    model, vectorizer, feature_names = load_resources()
    mismatches = []
    print(f"{'#':>2}  {'case':<42} {'text_prob':>9} {'final_prob':>10}  verdict")
    for i, (label, title, abstract, prev, pubs, grants, funding) in \
            enumerate(CASES, 1):
        o = original_predict(orig, title, abstract, prev, pubs, grants, funding)
        n = new_predict(model, vectorizer, feature_names, title, abstract,
                        prev, pubs, grants, funding)
        new_flat = {
            "text_prob": n["text_prob"],
            "abstract_quality": n["abstract_quality"],
            "funding_appropriateness": n["funding_appropriateness"],
            "pubs_boost": n["boosts"]["publications"],
            "grants_boost": n["boosts"]["successful_grants"],
            "quality_boost": n["boosts"]["abstract_quality"],
            "funding_boost": n["boosts"]["funding_appropriateness"],
            "final_prob": n["final_prob"],
        }
        diffs = []
        for f in FLOAT_FIELDS:
            if o[f] != new_flat[f]:
                diffs.append(f"{f}: orig={o[f]!r} new={new_flat[f]!r}")
        if o["verdict"] != n["verdict"]:
            diffs.append(f"verdict: orig={o['verdict']} new={n['verdict']}")
        if o["final_prob"] < 0.40:
            if o.get("missing_keywords") != n["missing_keywords"]:
                diffs.append("missing_keywords differ")
            if o.get("suggested_abstract") != n["suggested_abstract"]:
                diffs.append("suggested_abstract differs")
        status = "OK  " if not diffs else "FAIL"
        print(f"{i:>2}  {label:<42} {o['text_prob']:>9.6f} {o['final_prob']:>10.6f}  "
              f"{o['verdict']:<9} {status}")
        if diffs:
            mismatches.append((label, diffs))
    print()
    if mismatches:
        print(f"FAIL: {len(mismatches)}/{len(CASES)} cases mismatched:")
        for label, diffs in mismatches:
            print(f"  - {label}:")
            for d in diffs:
                print(f"      {d}")
        return False
    print(f"PASS: all {len(CASES)}/{len(CASES)} cases match exactly "
          "(text_prob, all boosts, final_prob, verdict, and — for LOW "
          "cases — missing keywords + suggested abstract).")
    return True


def test_parity():
    assert run_parity()


if __name__ == "__main__":
    sys.exit(0 if run_parity() else 1)
