"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  apiPost,
  fmtPct,
  PROPOSAL_KEY,
  SUGGESTED_KEY,
  type PredictResult,
} from "../lib/api";
import { BarChart } from "../lib/charts";

interface SuggestStored {
  abstract: string;
  title: string;
  researcher: string;
  institution: string;
  funding: number;
  prob: number;
}

export default function PredictPage() {
  const [researcherName, setResearcherName] = useState("");
  const [institution, setInstitution] = useState("");
  const [previousPublications, setPreviousPublications] = useState("No");
  const [successfulGrants, setSuccessfulGrants] = useState(0);
  const [prevTitle, setPrevTitle] = useState("");
  const [currTitle, setCurrTitle] = useState("");
  const [abstract, setAbstract] = useState("");
  const [fundingAmount, setFundingAmount] = useState(0);
  const [editedAbstract, setEditedAbstract] = useState("");
  const [result, setResult] = useState<PredictResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [storedSuggested, setStoredSuggested] = useState<SuggestStored | null>(null);
  const [loadedNote, setLoadedNote] = useState("");

  useEffect(() => {
    try {
      const raw = sessionStorage.getItem(SUGGESTED_KEY);
      if (raw) setStoredSuggested(JSON.parse(raw));
    } catch {
      /* ignore */
    }
  }, []);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setResult(null);
    setLoadedNote("");
    if (!currTitle.trim()) {
      setError("Please enter a title for the proposal.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiPost<PredictResult>("/api/predict", {
        researcher_name: researcherName,
        institution,
        previous_publications: previousPublications,
        successful_grants: successfulGrants,
        prev_title: prevTitle,
        curr_title: currTitle,
        abstract,
        funding_amount: fundingAmount,
      });
      setResult(res);
      // Store for Project Setup prefill (mirrors st.session_state).
      sessionStorage.setItem(
        PROPOSAL_KEY,
        JSON.stringify({
          title: currTitle,
          abstract,
          researcher_name: researcherName,
          institution,
          funding_amount: fundingAmount,
          predicted_acceptance: res.final_prob,
          previous_publications: previousPublications,
          successful_grants: successfulGrants,
          prev_title: prevTitle,
        })
      );
      if (res.suggested_abstract) {
        setEditedAbstract(res.suggested_abstract);
        sessionStorage.setItem(
          SUGGESTED_KEY,
          JSON.stringify({
            abstract: res.suggested_abstract,
            title: currTitle,
            researcher: researcherName,
            institution,
            funding: fundingAmount,
            prob: res.final_prob,
          } satisfies SuggestStored)
        );
        setStoredSuggested({
          abstract: res.suggested_abstract,
          title: currTitle,
          researcher: researcherName,
          institution,
          funding: fundingAmount,
          prob: res.final_prob,
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Prediction failed.");
    } finally {
      setLoading(false);
    }
  }

  function useSuggestedAbstract() {
    if (!storedSuggested) return;
    setCurrTitle(storedSuggested.title);
    setAbstract(storedSuggested.abstract);
    setResearcherName(storedSuggested.researcher);
    setInstitution(storedSuggested.institution);
    setFundingAmount(storedSuggested.funding);
    setResult(null);
    setLoadedNote("Suggested abstract loaded into the form above.");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const verdictClass =
    result?.verdict === "VERY HIGH" || result?.verdict === "HIGH"
      ? "success"
      : result?.verdict === "MODERATE"
        ? "info"
        : "error";

  return (
    <div>
      <h1>Grant Acceptance Prediction</h1>
      <p className="muted">
        A TF-IDF + RandomForest model scores your proposal text, then
        rule-based boosts for publications, prior grants, abstract quality
        and funding fit are added. The base model score plus each boost is
        shown below — that breakdown is the only &ldquo;explanation&rdquo;
        this system produces.
      </p>

      <form onSubmit={onSubmit}>
        <div className="grid-2">
          <div>
            <label className="field-label" htmlFor="researcher">Researcher Name</label>
            <input id="researcher" type="text" value={researcherName}
              onChange={(e) => setResearcherName(e.target.value)} />
          </div>
          <div>
            <label className="field-label" htmlFor="institution">Institution</label>
            <input id="institution" type="text" value={institution}
              onChange={(e) => setInstitution(e.target.value)} />
          </div>
          <div>
            <label className="field-label" htmlFor="pubs">Previous Publications</label>
            <select id="pubs" value={previousPublications}
              onChange={(e) => setPreviousPublications(e.target.value)}>
              <option>No</option>
              <option>Yes</option>
            </select>
          </div>
          <div>
            <label className="field-label" htmlFor="grants">Number of Previously Successful Grants</label>
            <input id="grants" type="number" min={0} max={100} step={1}
              value={successfulGrants}
              onChange={(e) => setSuccessfulGrants(parseInt(e.target.value || "0", 10))} />
          </div>
        </div>
        <label className="field-label" htmlFor="prev-title">Title of Previous Research (optional)</label>
        <input id="prev-title" type="text" value={prevTitle}
          onChange={(e) => setPrevTitle(e.target.value)} />
        <label className="field-label" htmlFor="curr-title">Title of Current Research Proposal</label>
        <input id="curr-title" type="text" value={currTitle}
          onChange={(e) => setCurrTitle(e.target.value)} />
        <label className="field-label" htmlFor="abstract">Abstract of Current Proposal</label>
        <textarea id="abstract" rows={10} value={abstract}
          onChange={(e) => setAbstract(e.target.value)} />
        <label className="field-label" htmlFor="funding">Requested Funding Amount</label>
        <input id="funding" type="number" min={0} step={1000}
          value={fundingAmount}
          onChange={(e) => setFundingAmount(parseFloat(e.target.value || "0"))} />
        <button className="btn-primary" type="submit" disabled={loading}>
          {loading ? "Predicting…" : "Predict Acceptance"}
        </button>
      </form>

      {error && <div className="notice error">{error}</div>}
      {loadedNote && <div className="notice success">{loadedNote}</div>}

      {result && (
        <div>
          <h2>Acceptance Prediction</h2>
          <details>
            <summary>Prediction Details</summary>
            <ul className="tight">
              <li>Base Model Score: {fmtPct(result.text_prob)}</li>
              <li>Publications: {result.has_publications ? "Yes" : "No"}</li>
              <li>Successful Grants: {result.successful_grants}</li>
              <li>Abstract Quality Score: {(result.abstract_quality * 100).toFixed(1)}%</li>
              <li>Funding Appropriateness: {(result.funding_appropriateness * 100).toFixed(1)}%</li>
              <li>Total Boost: {fmtPct(result.boost_total)}</li>
              <li>Final Probability: {fmtPct(result.final_prob)}</li>
            </ul>
          </details>
          <div className={`notice ${verdictClass}`}>
            <span className="verdict">
              {result.verdict === "VERY HIGH" && "🌟 VERY HIGH chance of acceptance — "}
              {result.verdict === "HIGH" && "✅ HIGH chance of acceptance — "}
              {result.verdict === "MODERATE" && "ℹ️ MODERATE chance of acceptance — "}
              {result.verdict === "LOW" && "❌ LOW chance of acceptance — "}
              {fmtPct(result.final_prob)}
            </span>
          </div>

          <h2>Model Contribution Breakdown</h2>
          <div className="chart-wrap">
            <div className="chart-title">Base model score and metadata boosts (percent points)</div>
            <BarChart
              data={Object.entries(result.contributions_pct).map(([label, value]) => ({ label, value }))}
              yLabel="Percent points"
            />
          </div>

          {result.final_prob >= 0.65 && (
            <div>
              <h2>Next Steps</h2>
              <div className="notice success">
                Your proposal has a high chance of acceptance! Head to{" "}
                <Link href="/setup">Project Setup</Link> to configure your
                project — the form there is already pre-filled from this prediction.
              </div>
            </div>
          )}

          {result.final_prob < 0.4 && (
            <div>
              <h2>🔍 Suggestions to Improve Your Proposal</h2>
              {result.improvement_points.map((p, i) => (
                <div key={i} className="notice info">{p}</div>
              ))}
              {result.quick_wins.length > 0 && (
                <div>
                  <h3>Quick Wins:</h3>
                  <ul className="tight">
                    {result.quick_wins.map((q, i) => <li key={i}>{q}</li>)}
                  </ul>
                </div>
              )}
              <h2>✍️ Suggested Abstract (editable)</h2>
              <textarea
                rows={14}
                value={editedAbstract}
                onChange={(e) => {
                  setEditedAbstract(e.target.value);
                  if (storedSuggested) {
                    const next = { ...storedSuggested, abstract: e.target.value };
                    setStoredSuggested(next);
                    sessionStorage.setItem(SUGGESTED_KEY, JSON.stringify(next));
                  }
                }}
              />
            </div>
          )}
        </div>
      )}

      <hr />
      <h2>Suggestion Utilities</h2>
      {storedSuggested ? (
        <div>
          <p>A suggested abstract is available from your last prediction run.</p>
          <button className="btn-secondary" type="button" onClick={useSuggestedAbstract}>
            Use Suggested Abstract for New Prediction
          </button>
        </div>
      ) : (
        <p className="muted">Run a prediction to generate tailored suggestions and a suggested abstract.</p>
      )}
    </div>
  );
}
