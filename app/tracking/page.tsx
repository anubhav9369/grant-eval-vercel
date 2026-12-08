"use client";

import { useEffect, useState } from "react";
import {
  apiGet,
  apiPost,
  fmtMoney,
  type BudgetInfo,
  type Issue,
  type Project,
  type ProjectUpdate,
} from "../lib/api";
import { GaugeChart, GroupedBarChart, LineChart } from "../lib/charts";

interface ProjectDetail {
  project: Project;
  phases: Project["phases"];
  updates: ProjectUpdate[];
  budget: BudgetInfo;
  issues: Issue[];
}

export default function TrackingPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<ProjectDetail | null>(null);
  const [phaseId, setPhaseId] = useState<number | null>(null);
  const [updateText, setUpdateText] = useState("");
  const [progress, setProgress] = useState(0);
  const [budgetUsed, setBudgetUsed] = useState(0);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);

  async function loadDetail(id: number) {
    setLoadingDetail(true);
    try {
      const data = await apiGet<ProjectDetail>(`/api/project?id=${id}`);
      setDetail(data);
      if (data.phases && data.phases.length > 0) setPhaseId(data.phases[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the project.");
    } finally {
      setLoadingDetail(false);
    }
  }

  useEffect(() => {
    apiGet<{ projects: Project[] }>("/api/projects")
      .then((data) => {
        setProjects(data.projects);
        if (data.projects.length > 0) {
          setSelectedId(data.projects[0].id);
          loadDetail(data.projects[0].id);
        }
      })
      .catch(() => setError("No projects found. Create one in Project Setup."));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function onSelectProject(id: number) {
    setSelectedId(id);
    setDetail(null);
    setMessage("");
    setError("");
    loadDetail(id);
  }

  const selectedPhase = detail?.phases?.find((p) => p.id === phaseId);
  const usedInPhase = (detail?.updates || [])
    .filter((u) => u.phase_id === phaseId)
    .reduce((s, u) => s + (u.budget_used || 0), 0);
  const remainingInPhase = selectedPhase
    ? Math.max(0, (selectedPhase.allocated_budget || 0) - usedInPhase)
    : 0;

  async function onSubmitUpdate(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setMessage("");
    if (!selectedId || !phaseId) return;
    if (!updateText.trim()) {
      setError("Please provide an update description.");
      return;
    }
    if (remainingInPhase > 0 && budgetUsed > remainingInPhase) {
      setError(`Budget used exceeds the phase's remaining budget (${fmtMoney(remainingInPhase)}).`);
      return;
    }
    setLoading(true);
    try {
      const res = await apiPost<{ ok: boolean; status: string }>("/api/updates", {
        project_id: selectedId,
        phase_id: phaseId,
        update_text: updateText,
        progress_percentage: progress,
        budget_used: budgetUsed,
      });
      setMessage(`✅ Update added successfully! Project status is now “${res.status}”.`);
      setUpdateText("");
      setProgress(0);
      setBudgetUsed(0);
      await loadDetail(selectedId);
      const data = await apiGet<{ projects: Project[] }>("/api/projects");
      setProjects(data.projects);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the update.");
    } finally {
      setLoading(false);
    }
  }

  if (projects.length === 0 && !loadingDetail) {
    return (
      <div>
        <h1>Project Tracking</h1>
        <div className="notice info">No projects found. Create one in <strong>Project Setup</strong>.</div>
        {error && <div className="notice error">{error}</div>}
      </div>
    );
  }

  return (
    <div>
      <h1>Project Tracking</h1>
      <label className="field-label" htmlFor="project-select">Select a project to track</label>
      <select
        id="project-select"
        value={selectedId ?? ""}
        onChange={(e) => onSelectProject(parseInt(e.target.value, 10))}
      >
        {projects.map((p) => (
          <option key={p.id} value={p.id}>[{p.id}] {p.title}</option>
        ))}
      </select>

      {loadingDetail && <p className="muted">Loading…</p>}
      {error && <div className="notice error">{error}</div>}
      {message && <div className="notice success">{message}</div>}

      {detail && (
        <div>
          <h2>Tracking: {detail.project.title}</h2>
          <div className="grid-2">
            <div>
              <p><strong>Researcher:</strong> {detail.project.researcher_name || "N/A"}</p>
              <p><strong>Institution:</strong> {detail.project.institution || "N/A"}</p>
              <p><strong>Total Budget:</strong> {fmtMoney(detail.project.total_budget)}</p>
              <p><strong>Status:</strong> {detail.project.status}</p>
              <p><strong>Dates:</strong> {detail.project.start_date} to {detail.project.end_date}</p>
            </div>
            <div>
              <p><strong>Budget Used:</strong> {fmtMoney(detail.budget.total_used)}</p>
              <p><strong>Budget Remaining:</strong> {fmtMoney(detail.budget.remaining)}</p>
              <p><strong>Utilization:</strong> {detail.budget.utilization_percent.toFixed(1)}%</p>
              <GaugeChart value={detail.budget.utilization_percent} />
            </div>
          </div>

          {detail.issues.length > 0 && (
            <div>
              <h2>⚠️ Project Issues</h2>
              {detail.issues.map((issue, i) => (
                <div key={i} className={`notice ${issue.severity === "high" ? "error" : "warn"}`}>
                  <strong>{issue.type.charAt(0).toUpperCase() + issue.type.slice(1)}:</strong> {issue.message}
                </div>
              ))}
            </div>
          )}

          <h2>Add Progress Update</h2>
          {(!detail.phases || detail.phases.length === 0) ? (
            <div className="notice info">No phases defined. Add phases in <strong>Project Setup</strong>.</div>
          ) : (
            <form onSubmit={onSubmitUpdate}>
              <label className="field-label" htmlFor="phase-select">Select Phase</label>
              <select
                id="phase-select"
                value={phaseId ?? ""}
                onChange={(e) => setPhaseId(parseInt(e.target.value, 10))}
              >
                {detail.phases.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.phase_name} ({fmtMoney(p.allocated_budget)})
                  </option>
                ))}
              </select>
              <label className="field-label" htmlFor="update-text">Update Description</label>
              <textarea id="update-text" rows={6} value={updateText}
                onChange={(e) => setUpdateText(e.target.value)} />
              <label className="field-label" htmlFor="progress">
                Progress Percentage: {progress}%
              </label>
              <input id="progress" type="range" min={0} max={100} value={progress}
                onChange={(e) => setProgress(parseInt(e.target.value, 10))} />
              <label className="field-label" htmlFor="budget-used">
                Budget Used in This Update ($) — remaining in phase: {fmtMoney(remainingInPhase)}
              </label>
              <input id="budget-used" type="number" min={0}
                max={remainingInPhase > 0 ? remainingInPhase : 999999999}
                step={100} value={budgetUsed}
                onChange={(e) => setBudgetUsed(parseFloat(e.target.value || "0"))} />
              <button className="btn-primary" type="submit" disabled={loading}>
                {loading ? "Saving…" : "Submit Update"}
              </button>
            </form>
          )}

          <h2>Progress History</h2>
          {detail.updates.length === 0 ? (
            <div className="notice info">No updates yet.</div>
          ) : (
            <div>
              <div className="chart-wrap">
                <div className="chart-title">Project Progress Over Time</div>
                <LineChart
                  data={[...detail.updates].reverse().map((u) => ({
                    x: u.update_date,
                    y: u.progress_percentage,
                  }))}
                />
              </div>
              {detail.budget.by_phase.length > 0 && (
                <div className="chart-wrap">
                  <div className="chart-title">Budget Allocation vs. Usage by Phase</div>
                  <GroupedBarChart
                    data={detail.budget.by_phase.map((p) => ({
                      label: p.phase_name,
                      allocated: p.allocated_budget,
                      used: p.used,
                    }))}
                  />
                </div>
              )}
              {detail.updates.map((u) => (
                <details key={u.id}>
                  <summary>Update on {u.update_date} — {u.phase_name}</summary>
                  <p><strong>Progress:</strong> {u.progress_percentage}%</p>
                  <p><strong>Budget Used:</strong> {fmtMoney(u.budget_used)}</p>
                  <p>{u.update_text}</p>
                </details>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
