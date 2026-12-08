# api/predict.py — POST /api/predict
# Grant acceptance prediction: TF-IDF (1000 features) + RandomForest
# predict_proba, plus the original's hand-written heuristic boosts.
# No SciBERT, no XGBoost, no SHAP — see README.md.
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from http.server import BaseHTTPRequestHandler

from _lib.http import log_server_error, read_json, send_error, send_json
from _lib.model import load_resources
from _lib.scoring import predict


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        data = read_json(self)
        if data is None:
            send_error(self, 400, "Invalid JSON body.")
            return
        curr_title = data.get("curr_title", "")
        if not isinstance(curr_title, str) or not curr_title.strip():
            send_error(self, 400, "Please enter a title for the proposal.")
            return
        try:
            successful_grants = int(data.get("successful_grants", 0))
            funding_amount = float(data.get("funding_amount", 0))
        except (TypeError, ValueError):
            send_error(self, 400,
                       "successful_grants and funding_amount must be numbers.")
            return
        if successful_grants < 0 or successful_grants > 100:
            send_error(self, 400,
                       "successful_grants must be between 0 and 100.")
            return
        if funding_amount < 0:
            send_error(self, 400, "funding_amount must be 0 or more.")
            return
        previous_publications = data.get("previous_publications", "No")
        if previous_publications not in ("Yes", "No"):
            send_error(self, 400,
                       'previous_publications must be "Yes" or "No".')
            return
        try:
            model, vectorizer, feature_names = load_resources()
            result = predict(
                model, vectorizer, feature_names,
                curr_title=curr_title,
                abstract=data.get("abstract", "") or "",
                prev_title=data.get("prev_title", "") or "",
                previous_publications=previous_publications,
                successful_grants=successful_grants,
                funding_amount=funding_amount,
            )
        except Exception:
            log_server_error("predict: prediction failed")
            send_error(self, 500, "Prediction failed. Please try again.")
            return
        result["researcher_name"] = data.get("researcher_name", "") or ""
        result["institution"] = data.get("institution", "") or ""
        send_json(self, 200, result)

    def do_GET(self):
        send_error(self, 405, "Use POST with a JSON body.")
