# api/_lib/model.py — lazy singleton loading of the shipped model artefacts.
# Same files, same joblib.load calls as app.py's load_resources().
import json
import os

import joblib

_MODEL = None
_VECTORIZER = None
_FEATURE_NAMES = None
_LOADED = False


def _models_dir():
    return os.path.join(os.path.dirname(__file__), "..", "models")


def load_resources():
    """Load (model, vectorizer, feature_names) once per warm instance."""
    global _MODEL, _VECTORIZER, _FEATURE_NAMES, _LOADED
    if _LOADED:
        return _MODEL, _VECTORIZER, _FEATURE_NAMES
    base = _models_dir()
    _MODEL = joblib.load(os.path.join(base, "grant_acceptance_model.pkl"))
    _VECTORIZER = joblib.load(os.path.join(base, "tfidf_vectorizer.pkl"))
    feature_names_path = os.path.join(base, "feature_names.json")
    if os.path.exists(feature_names_path):
        with open(feature_names_path, "r") as f:
            _FEATURE_NAMES = json.load(f)
    else:
        _FEATURE_NAMES = None
    _LOADED = True
    return _MODEL, _VECTORIZER, _FEATURE_NAMES
