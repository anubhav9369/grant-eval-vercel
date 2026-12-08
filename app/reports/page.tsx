"use client";

import { useEffect, useState } from "react";
import { apiGet, type ReportsSummary } from "../lib/api";
import { BarChart, PieChart } from "../lib/charts";

export default function ReportsPage() {
  const [summary, setSummary] = useState<ReportsSummary | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiGet<ReportsSummary>("/api/reports")
      .then(setSummary)
      .catch(() => setError("No projects found. Create a project in Project Setup."));
  }, []);

  if (!summary) {
    return (
      <div>
        <h1>Grant Management Reports</h1>
        {error ? (
          <div className="notice info">{error}</div>
        ) : (
          <p className="muted">Loading…</p>
        )}
      </div>
    );
  }

  return (
    <div>
      <h1>Grant Management Reports</h1>
      <div className="grid-4">
        <div className="metric">
          <div className="value">{summary.total_projects}</div>
          <div className="label">Total Projects</div>
        </div>
        <div className="metric">
          <div className="value">{summary.active_projects}</div>
          <div className="label">Active Projects</div>
        </div>
        <div className="metric">
          <div className="value">{summary.completed_projects}</div>
          <div className="label">Completed Projects</div>
        </div>
        <div className="metric">
          <div className="value">{summary.total_utilization_percent.toFixed(1)}%</div>
          <div className="label">Total Budget Utilization</div>
        </div>
      </div>

      <h2>Project Status Distribution</h2>
      <div className="chart-wrap">
        <PieChart
          data={Object.entries(summary.status_counts).map(([label, value]) => ({ label, value }))}
        />
      </div>

      <h2>Budget Utilization by Project</h2>
      <div className="chart-wrap">
        <BarChart
          data={summary.budget_by_project.map((p) => ({
            label: `${p.project} (${p.status})`,
            value: p.utilization_percent,
          }))}
          yLabel="Budget Utilization %"
        />
      </div>

      <h2>Project Issues Report</h2>
      {summary.issues.length === 0 ? (
        <div className="notice success">✅ No issues detected across all projects!</div>
      ) : (
        <div>
          <table>
            <thead>
              <tr>
                <th>Project</th>
                <th>Type</th>
                <th>Severity</th>
                <th>Message</th>
              </tr>
            </thead>
            <tbody>
              {summary.issues.map((issue, i) => (
                <tr key={i}>
                  <td>{issue.project}</td>
                  <td>{issue.type}</td>
                  <td>{issue.severity}</td>
                  <td>{issue.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="chart-wrap">
            <div className="chart-title">Issues by Type</div>
            <BarChart
              data={Object.entries(summary.issues_by_type).map(([label, value]) => ({ label, value }))}
            />
          </div>
        </div>
      )}
    </div>
  );
}
