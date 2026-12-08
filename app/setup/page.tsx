"use client";

import { useEffect, useState } from "react";
import {
  apiGet,
  apiPost,
  fmtMoney,
  PROPOSAL_KEY,
  type Project,
} from "../lib/api";

interface PhaseInput {
  name: string;
  budget: number;
  duration: number;
}

function todayPlus(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

export default function SetupPage() {
  const [title, setTitle] = useState("");
  const [researcherName, setResearcherName] = useState("");
  const [institution, setInstitution] = useState("");
  const [totalBudget, setTotalBudget] = useState(0);
  const [abstract, setAbstract] = useState("");
  const [startDate, setStartDate] = useState(todayPlus(0));
  const [endDate, setEndDate] = useState(todayPlus(365));
  const [numPhases, setNumPhases] = useState(3);
  const [phases, setPhases] = useState<PhaseInput[]>([
    { name: "Phase 1", budget: 0, duration: 90 },
    { name: "Phase 2", budget: 0, duration: 90 },
    { name: "Phase 3", budget: 0, duration: 90 },
  ]);
  const [predictedAcceptance, setPredictedAcceptance] = useState(0);
  const [projects, setProjects] = useState<Project[]>([]);
  const [message, setMessage] = useState("");
  const [warning, setWarning] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function loadProjects() {
    try {
      const data = await apiGet<{ projects: Project[] }>("/api/projects");
      setProjects(data.projects);
    } catch {
      /* list is best-effort; the form still works */
    }
  }

  useEffect(() => {
    loadProjects();
    try {
      const raw = sessionStorage.getItem(PROPOSAL_KEY);
      if (raw) {
        const pre = JSON.parse(raw);
        if (pre.title) setTitle(pre.title);
        if (pre.abstract) setAbstract(pre.abstract);
        if (pre.researcher_name) setResearcherName(pre.researcher_name);
        if (pre.institution) setInstitution(pre.institution);
        if (pre.funding_amount) setTotalBudget(Number(pre.funding_amount));
        if (pre.predicted_acceptance) setPredictedAcceptance(Number(pre.predicted_acceptance));
      }
    } catch {
      /* ignore */
    }
  }, []);

  function changeNumPhases(n: number) {
    const count = Math.max(1, Math.min(10, n));
    setNumPhases(count);
    setPhases((prev) => {
      const next = [...prev];
      while (next.length < count) {
        next.push({ name: `Phase ${next.length + 1}`, budget: 0, duration: 90 });
      }
      return next.slice(0, count);
    });
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setMessage("");
    setWarning("");
    if (!title.trim()) {
      setError("Project title is required.");
      return;
    }
    if (endDate <= startDate) {
      setError("End date must be after start date.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiPost<{ project_id: number; warning: string | null }>(
        "/api/projects",
        {
          title,
          abstract,
          researcher_name: researcherName,
          institution,
          total_budget: totalBudget,
          start_date: startDate,
          end_date: endDate,
          predicted_acceptance: predictedAcceptance,
          phases,
        }
      );
      setMessage(`✅ Project created successfully! Project ID: ${res.project_id}`);
      if (res.warning) setWarning(res.warning);
      sessionStorage.removeItem(PROPOSAL_KEY);
      setTitle("");
      setAbstract("");
      setPredictedAcceptance(0);
      await loadProjects();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the project.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <h1>Project Setup</h1>
      <h2>Create New Project</h2>
      <form onSubmit={onSubmit}>
        <div className="grid-2">
          <div>
            <label className="field-label" htmlFor="title">Project Title</label>
            <input id="title" type="text" value={title} onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div>
            <label className="field-label" htmlFor="researcher">Researcher Name</label>
            <input id="researcher" type="text" value={researcherName} onChange={(e) => setResearcherName(e.target.value)} />
          </div>
          <div>
            <label className="field-label" htmlFor="institution">Institution</label>
            <input id="institution" type="text" value={institution} onChange={(e) => setInstitution(e.target.value)} />
          </div>
          <div>
            <label className="field-label" htmlFor="budget">Total Budget ($)</label>
            <input id="budget" type="number" min={0} step={1000} value={totalBudget}
              onChange={(e) => setTotalBudget(parseFloat(e.target.value || "0"))} />
          </div>
        </div>
        <label className="field-label" htmlFor="abstract">Project Abstract</label>
        <textarea id="abstract" rows={5} value={abstract} onChange={(e) => setAbstract(e.target.value)} />
        <div className="grid-2">
          <div>
            <label className="field-label" htmlFor="start">Project Start Date</label>
            <input id="start" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
          </div>
          <div>
            <label className="field-label" htmlFor="end">Project End Date</label>
            <input id="end" type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
          </div>
        </div>

        <h3>Project Phases</h3>
        <div className="notice info">Define phases below. The sum of phase budgets should equal the total budget.</div>
        <label className="field-label" htmlFor="num-phases">Number of Phases</label>
        <input id="num-phases" type="number" min={1} max={10} step={1} value={numPhases}
          onChange={(e) => changeNumPhases(parseInt(e.target.value || "3", 10))} />
        {phases.map((ph, i) => (
          <div key={i} className="phase-row">
            <strong>Phase {i + 1}</strong>
            <div className="grid-3">
              <div>
                <label className="field-label">Name</label>
                <input type="text" value={ph.name}
                  onChange={(e) => setPhases((prev) => prev.map((p, j) => (j === i ? { ...p, name: e.target.value } : p)))} />
              </div>
              <div>
                <label className="field-label">Budget ($)</label>
                <input type="number" min={0} step={1000} value={ph.budget}
                  onChange={(e) => setPhases((prev) => prev.map((p, j) => (j === i ? { ...p, budget: parseFloat(e.target.value || "0") } : p)))} />
              </div>
              <div>
                <label className="field-label">Duration (days)</label>
                <input type="number" min={1} value={ph.duration}
                  onChange={(e) => setPhases((prev) => prev.map((p, j) => (j === i ? { ...p, duration: parseInt(e.target.value || "1", 10) } : p)))} />
              </div>
            </div>
          </div>
        ))}
        <button className="btn-primary" type="submit" disabled={loading}>
          {loading ? "Creating…" : "✅ Create Project"}
        </button>
      </form>

      {error && <div className="notice error">{error}</div>}
      {message && <div className="notice success">{message}<br />Go to <strong>Project Tracking</strong> to log progress updates.</div>}
      {warning && <div className="notice warn">⚠️ {warning}</div>}

      <hr />
      <h2>Existing Projects</h2>
      {projects.length === 0 ? (
        <div className="notice info">No projects yet. Use the form above to create one.</div>
      ) : (
        projects.map((p) => (
          <details key={p.id}>
            <summary>Project {p.id}: {p.title}</summary>
            <div className="grid-2">
              <div>
                <p><strong>Researcher:</strong> {p.researcher_name || "N/A"}</p>
                <p><strong>Institution:</strong> {p.institution || "N/A"}</p>
                <p><strong>Budget:</strong> {fmtMoney(p.total_budget)}</p>
                <p><strong>Status:</strong> {p.status}</p>
                <p><strong>Dates:</strong> {p.start_date} to {p.end_date}</p>
              </div>
              <div>
                <p><strong>Acceptance Probability:</strong> {(p.predicted_acceptance * 100).toFixed(2)}%</p>
                <p><strong>Project Phases:</strong></p>
                <ul className="tight">
                  {(p.phases || []).map((ph) => (
                    <li key={ph.id}>{ph.phase_name}: {fmtMoney(ph.allocated_budget)}</li>
                  ))}
                </ul>
              </div>
            </div>
          </details>
        ))
      )}
    </div>
  );
}
