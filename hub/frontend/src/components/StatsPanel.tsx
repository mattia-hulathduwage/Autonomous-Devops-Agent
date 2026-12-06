import type { Incident } from "../api/types";

function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds.toFixed(1)}s`;
  if (seconds < 3600) return `${(seconds / 60).toFixed(1)}m`;
  return `${(seconds / 3600).toFixed(1)}h`;
}

interface Props {
  incidents: Incident[];
  title?: string;
  /** One line under the title saying what the numbers cover. */
  subtitle?: string;
}

export function StatsPanel({ incidents, title = "Overview", subtitle }: Props) {
  const total = incidents.length;

  const tierCounts = { tier1: 0, tier2: 0, unmatched: 0 } as Record<string, number>;
  for (const i of incidents) {
    tierCounts[i.diagnosis_tier] = (tierCounts[i.diagnosis_tier] ?? 0) + 1;
  }

  const succeeded = incidents.filter((i) => i.status === "succeeded").length;
  const failed = incidents.filter((i) => i.status === "failed").length;
  const resolvedOutcomes = succeeded + failed;
  const successRate = resolvedOutcomes > 0 ? (succeeded / resolvedOutcomes) * 100 : null;

  const resolutionTimes = incidents
    .filter((i) => i.resolved_at)
    .map((i) => (new Date(i.resolved_at as string).getTime() - new Date(i.detected_at).getTime()) / 1000)
    .filter((seconds) => seconds >= 0);
  const avgMttr =
    resolutionTimes.length > 0 ? resolutionTimes.reduce((sum, s) => sum + s, 0) / resolutionTimes.length : null;

  const pendingApproval = incidents.filter((i) => i.status === "pending_approval").length;

  return (
    <section className="panel">
      <h2 style={subtitle ? { marginBottom: 4 } : undefined}>{title}</h2>
      {subtitle && (
        <p className="hint" style={{ margin: "0 0 14px" }}>
          {subtitle}
        </p>
      )}
      <div className="kpi-grid">
        <div className="kpi-tile">
          <div className="value">{total}</div>
          <div className="label">Total incidents</div>
        </div>
        <div className="kpi-tile">
          <div className="value">{successRate !== null ? `${successRate.toFixed(0)}%` : "—"}</div>
          <div className="label">Success rate ({resolvedOutcomes} resolved)</div>
        </div>
        <div className="kpi-tile">
          <div className="value">{avgMttr !== null ? formatDuration(avgMttr) : "—"}</div>
          <div className="label">Avg. time to resolve (MTTR)</div>
        </div>
        <div className="kpi-tile">
          <div className="value">{pendingApproval}</div>
          <div className="label">Awaiting human approval</div>
        </div>
        <div className="kpi-tile">
          <div className="value">{tierCounts.tier1}</div>
          <div className="label">Diagnosed by Tier 1 (script)</div>
        </div>
        <div className="kpi-tile">
          <div className="value">{tierCounts.tier2}</div>
          <div className="label">Diagnosed by Tier 2 (AI)</div>
        </div>
        <div className="kpi-tile">
          <div className="value">{tierCounts.unmatched}</div>
          <div className="label">Unmatched / undiagnosed</div>
        </div>
      </div>
    </section>
  );
}
