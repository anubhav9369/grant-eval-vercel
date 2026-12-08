# api/_lib/scoring.py — pure scoring functions, ported VERBATIM from
# app.py in anubhav9369/Enhancing-Monitoring-and-Management-of-Research-Grants-Using-AI.
#
# Nothing here is "improved": the hardcoded duration_days=365, the exact
# boost constants, the keyword lists, the verdict bands and the clip to
# [0, 1] are all copied as-is. The only change vs app.py is that
# generate_suggested_abstract() no longer writes to st.session_state —
# it just returns the string (the caller returns it in the API response).
# This module has no Streamlit, no DB and no model dependency except the
# predict() function, which takes a loaded (model, vectorizer) pair.
import re

import numpy as np

# Hardcoded in the original app: there is no duration input in the form.
DURATION_DAYS = 365

IMPORTANT_KEYWORDS = [
    "innovative", "novel", "collaborative", "methodology", "impact",
    "framework", "validated", "rigorous", "systematic", "transformative",
    "approach", "strategy", "evaluation", "dissemination", "benchmarks",
]

VERDICT_BANDS = [(0.80, "VERY HIGH"), (0.65, "HIGH"), (0.40, "MODERATE")]


def verdict_for(final_prob):
    for threshold, label in VERDICT_BANDS:
        if final_prob >= threshold:
            return label
    return "LOW"


def calculate_abstract_quality(text):
    quality_indicators = [
        "collaborative", "research", "theory", "supported", "funded",
        "conference", "division", "need", "2025", "innovative",
        "novel", "breakthrough", "advanced", "cutting-edge",
        "impact", "significant", "transformative", "methodology",
        "rigorous", "systematic", "comprehensive", "validated", "framework",
        "approach", "strategy"
    ]
    text_lower = (text or "").lower()
    quality_score = sum(1 for ind in quality_indicators if ind in text_lower)

    methodology_indicators = [r"phase \d", r"step \d", r"first.*second.*third", r"methodology", r"approach", r"framework", r"strategy", r"aims?"]
    for pattern in methodology_indicators:
        if re.search(pattern, text_lower):
            quality_score += 2

    for ind in ["collaborative", "collaboration", "team", "partnership"]:
        if ind in text_lower:
            quality_score += 2

    return min(quality_score / 40, 1.0)


def calculate_funding_appropriateness(amount, abstract_length):
    # NOTE: abstract_length is accepted but never used — same as the original.
    if amount < 100000:
        return 0.3
    elif amount < 300000:
        return 0.7
    elif amount < 800000:
        return 1.0
    elif amount < 1500000:
        return 0.8
    else:
        return 0.5


def get_missing_keywords(text, important_keywords):
    text_lower = (text or "").lower()
    return [kw for kw in important_keywords if kw not in text_lower]


def generate_suggested_abstract(original_abstract, curr_title, missing_keywords, include_publication_note):
    if not original_abstract:
        original_abstract = ""
    pieces = [
        f"{curr_title}. {original_abstract.strip()}",
        "\n\nProblem & Motivation:\nThis proposal addresses a clear problem with direct scientific and societal relevance. We identify the gap in the literature and the potential impact.",
        "\n\nMethodology & Workplan:\nThe project is organized into clear phases: (1) design and development, (2) validation and experiments, (3) evaluation and dissemination. Each phase contains defined tasks, deliverables, and timelines using rigorous experimental design and appropriate statistical methods.",
        "\n\nExpected Outcomes & Impact:\nWe expect novel validated contributions with demonstrable impact on relevant stakeholders and pathways to dissemination (conference/journal publications, open-source tools, workshops).",
    ]
    if missing_keywords:
        pieces.append(f"\n\nKeywords / Focus Areas: {', '.join(missing_keywords[:7])}.")
    if include_publication_note:
        pieces.append("\n\nTeam & Track Record:\nThe team has prior publications and experience in closely related topics providing the necessary expertise to deliver this work.")
    else:
        pieces.append("\n\nTeam & Support:\nWe will emphasize collaborations, institutional facilities, and advisory support to strengthen the project execution plan.")

    return "\n".join(pieces)


def improvement_points(combined_text, abstract, abstract_quality,
                       funding_appropriateness, has_pubs, successful_grants,
                       missing_keywords):
    """The improvement-suggestion rules from the Predict page (final_prob < 0.40)."""
    points = []
    if abstract_quality < 0.4:
        points.append("Improve abstract structure — Add clearer methodology, step-by-step plan or phases, and explicit objectives and deliverables.")
    if missing_keywords:
        points.append(f"Add strong scientific keywords currently missing: {', '.join(missing_keywords[:7])}.")
    if not has_pubs:
        points.append("No publications noted — reference prior papers or emphasize team expertise and collaborations.")
    if funding_appropriateness < 0.6:
        points.append("Funding requested may be misaligned — justify budget line-items or adjust the amount.")
    if successful_grants == 0:
        points.append("No prior successful grants — highlight institutional support, mentorship, or pilot data.")
    if len((abstract or "").strip()) < 120:
        points.append("Abstract is too short — expand motivation, methodology, and expected outcomes (aim 150–300 words).")
    method_patterns = [r"methodolog", r"approach", r"phase", r"experiment", r"evaluat", r"validat", r"benchmark"]
    if not any(re.search(p, combined_text.lower()) for p in method_patterns):
        points.append("Methodology details lacking — specify experiments, datasets, evaluation metrics and success criteria.")
    if not points:
        points.append("Refine your abstract and methodology for stronger justification.")
    return points


def quick_wins(abstract, funding_appropriateness, has_pubs, missing_keywords):
    wins = []
    if missing_keywords:
        wins.append(f"Insert keywords: {', '.join(missing_keywords[:5])}")
    if len((abstract or "").strip()) < 120:
        wins.append("Expand abstract to include methodology and expected outcomes")
    if not has_pubs:
        wins.append("Add team/mentorship details or cite prior relevant work")
    if funding_appropriateness < 0.6:
        wins.append("Add budget justification or adjust requested amount")
    return wins


def predict(model, vectorizer, feature_names, curr_title, abstract, prev_title,
            previous_publications, successful_grants, funding_amount):
    """Full prediction pipeline, verbatim from app.py's Predict page.

    Returns a dict with text_prob, each boost component, final_prob,
    verdict, contribution percentages, and (when final_prob < 0.40)
    missing keywords / improvement points / quick wins / suggested abstract.
    """
    combined_text = f"{curr_title}. {abstract}. {prev_title}"
    X_text = vectorizer.transform([combined_text])

    if feature_names and 'numerical_features' in feature_names:
        numerical_features = feature_names['numerical_features']
        numerical_vector = np.zeros((1, len(numerical_features)))
        if 'duration_days' in numerical_features:
            numerical_vector[0, numerical_features.index('duration_days')] = DURATION_DAYS
        X = np.hstack((X_text.toarray(), numerical_vector))
    else:
        X = X_text

    try:
        text_prob = float(model.predict_proba(X)[0][1])
    except Exception:
        X_arr = X.toarray() if hasattr(X, "toarray") else np.asarray(X)
        text_prob = float(model.predict_proba(X_arr)[0][1])

    abstract_quality = calculate_abstract_quality(combined_text)
    funding_appropriateness = calculate_funding_appropriateness(
        funding_amount, len(abstract or ""))
    has_pubs = (previous_publications == "Yes")

    pubs_boost = 0.15 if has_pubs else 0.0
    # np.exp (not math.exp): the original uses np.exp, and the two differ
    # in the last bit — bit-exact parity requires the same function.
    grants_boost = (0.1 * (1 - np.exp(-0.3 * successful_grants))
                    if successful_grants > 0 else 0.0)
    quality_boost = 0.2 * abstract_quality
    funding_boost = 0.1 * funding_appropriateness
    boost = pubs_boost + grants_boost + quality_boost + funding_boost

    final_prob = max(0.0, min(1.0, text_prob + boost))

    result = {
        "text_prob": text_prob,
        "abstract_quality": abstract_quality,
        "funding_appropriateness": funding_appropriateness,
        "has_publications": has_pubs,
        "successful_grants": int(successful_grants),
        "boosts": {
            "publications": pubs_boost,
            "successful_grants": grants_boost,
            "abstract_quality": quality_boost,
            "funding_appropriateness": funding_boost,
        },
        "boost_total": boost,
        "final_prob": final_prob,
        "verdict": verdict_for(final_prob),
        "contributions_pct": {
            "Base Model (text)": text_prob * 100,
            "Publications Boost": pubs_boost * 100,
            "Successful Grants Boost": grants_boost * 100,
            "Abstract Quality Boost": quality_boost * 100,
            "Funding Appropriateness Boost": funding_boost * 100,
        },
    }

    if final_prob < 0.40:
        missing = get_missing_keywords(combined_text, IMPORTANT_KEYWORDS)
        result["missing_keywords"] = missing
        result["improvement_points"] = improvement_points(
            combined_text, abstract, abstract_quality,
            funding_appropriateness, has_pubs, successful_grants, missing)
        result["quick_wins"] = quick_wins(
            abstract, funding_appropriateness, has_pubs, missing)
        result["suggested_abstract"] = generate_suggested_abstract(
            abstract, curr_title, missing, has_pubs)
    else:
        result["missing_keywords"] = []
        result["improvement_points"] = []
        result["quick_wins"] = []
        result["suggested_abstract"] = None

    return result
