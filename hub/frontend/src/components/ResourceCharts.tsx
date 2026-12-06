import { useCallback, useState } from "react";
import { getContainerStats } from "../api/client";
import type { RestartEvent, StatsPoint } from "../api/types";
import { usePolling } from "../hooks/usePolling";
import { formatValue, type Unit } from "../lib/format";
import { LineChart, RestartGlyph, type Marker, type Series } from "./LineChart";

// The hub keeps 7 days. Short ranges refresh as fast as the agent reports;
// long ones change too slowly to be worth refetching every few seconds.
const RANGES = [
  { label: "5 min", seconds: 5 * 60, pollMs: 5000 },
  { label: "15 min", seconds: 15 * 60, pollMs: 5000 },
  { label: "1 hour", seconds: 3600, pollMs: 10000 },
  { label: "6 hours", seconds: 6 * 3600, pollMs: 30000 },
  { label: "24 hours", seconds: 24 * 3600, pollMs: 60000 },
  { label: "7 days", seconds: 7 * 24 * 3600, pollMs: 120000 },
];
const TABLE_ROWS = 30;

type Field = Exclude<keyof StatsPoint, "t">;

interface ChartDef {
  title: string;
  unit: Unit;
  minMax?: number;
  series: { field: Field; label: string; color: string }[];
}

const CHARTS: ChartDef[] = [
  { title: "CPU usage", unit: "percent", minMax: 10, series: [{ field: "cpu_percent", label: "CPU", color: "var(--series-1)" }] },
  {
    title: "Memory usage",
    unit: "mb",
    minMax: 64,
    series: [{ field: "memory_usage_mb", label: "Memory", color: "var(--series-1)" }],
  },
  {
    title: "Network I/O",
    unit: "bps",
    minMax: 1024,
    series: [
      { field: "net_rx_bps", label: "Received", color: "var(--series-1)" },
      { field: "net_tx_bps", label: "Sent", color: "var(--series-2)" },
    ],
  },
  {
    title: "Disk I/O",
    unit: "bps",
    minMax: 1024,
    series: [
      { field: "block_read_bps", label: "Read", color: "var(--series-1)" },
      { field: "block_write_bps", label: "Write", color: "var(--series-2)" },
    ],
  },
];

/** Plain-language reason for a restart, from the incident's signal. */
function restartReason(signal: string): string {
  const detail = signal.match(/\((.*)\)/)?.[1];
  const withDetail = (text: string) => (detail ? `${text} (${detail})` : text);
  if (signal.startsWith("resource:memory_high")) return withDetail("High memory");
  if (signal.startsWith("resource:cpu_high")) return withDetail("High CPU");
  if (signal.startsWith("resource:disk_full")) return "Disk almost full";
  if (signal.startsWith("status:unhealthy")) return "Health check failing";
  if (signal.startsWith("status:")) return `Container ${signal.slice("status:".length)}`;
  return signal;
}

function restartLabel(r: RestartEvent): string {
  return `${r.succeeded ? "Restarted" : "Restart failed"} · incident #${r.incident_id}`;
}

function latest(points: StatsPoint[], field: Field): number | null {
  for (let i = points.length - 1; i >= 0; i--) {
    const v = points[i][field];
    if (v != null) return v;
  }
  return null;
}

/** CPU, memory, network and disk charts for one container, from the hub's stored history (up to 7 days). */
export function ResourceCharts({ agentId, name, running }: { agentId: string; name: string; running: boolean }) {
  const [range, setRange] = useState(RANGES[1]);
  const [asTable, setAsTable] = useState(false);

  return (
    <section className="panel resource-panel">
      <div className="resource-head">
        <h3>Resource usage</h3>
        <div className="resource-controls">
          <div className="segmented" role="group" aria-label="Time range">
            {RANGES.map((r) => (
              <button
                key={r.seconds}
                type="button"
                className={r === range ? "active" : ""}
                aria-pressed={r === range}
                onClick={() => setRange(r)}
              >
                {r.label}
              </button>
            ))}
          </div>
          <div className="segmented" role="group" aria-label="View">
            <button type="button" className={!asTable ? "active" : ""} aria-pressed={!asTable} onClick={() => setAsTable(false)}>
              Charts
            </button>
            <button type="button" className={asTable ? "active" : ""} aria-pressed={asTable} onClick={() => setAsTable(true)}>
              Table
            </button>
          </div>
        </div>
      </div>

      {/* Keyed by range so switching fetches the new range straight away. */}
      <ResourceData key={range.seconds} agentId={agentId} name={name} running={running} range={range} asTable={asTable} />
    </section>
  );
}

function ResourceData({
  agentId,
  name,
  running,
  range,
  asTable,
}: {
  agentId: string;
  name: string;
  running: boolean;
  range: (typeof RANGES)[number];
  asTable: boolean;
}) {
  const fetcher = useCallback(() => getContainerStats(agentId, name, range.seconds), [agentId, name, range.seconds]);
  const { data, error } = usePolling(fetcher, range.pollMs);

  const points = data?.points ?? [];
  const times = points.map((p) => Date.parse(p.t));
  // The window ends at the hub's clock, so a clock difference between this
  // browser and the hub can't push everything off the chart.
  const end = data ? Date.parse(data.now) : Date.now();
  const start = end - range.seconds * 1000;
  // A gap of a few missing buckets means the agent or container was down.
  const gapMs = Math.max(60, (data?.step_seconds ?? 5) * 3) * 1000;
  const longRange = range.seconds > 24 * 3600 - 1;
  const restarts = data?.restarts ?? [];
  const markers: Marker[] = restarts.map((r) => ({
    t: Date.parse(r.t),
    label: restartLabel(r),
    failed: !r.succeeded,
  }));

  return (
    <>
      {error && <p className="hint" style={{ color: "var(--crit)" }}>Couldn't load usage: {error.message}</p>}
      {data && points.length === 0 && (
        <p className="hint">
          {running
            ? "No readings in this time range yet. New points appear within a few seconds."
            : "No readings in this time range. The container isn't running right now."}
        </p>
      )}

      {points.length > 0 && !asTable && (
        <div className="chart-grid">
          {CHARTS.map((c) => {
            const series: Series[] = c.series.map((s) => ({
              key: s.field,
              label: s.label,
              color: s.color,
              values: points.map((p) => p[s.field]),
            }));
            return (
              <div key={c.title} className="chart-card">
                <div className="chart-card-head">
                  <h4>{c.title}</h4>
                  {/* Latest values as text: the legend for two-series charts, the headline for one. */}
                  <div className="chart-legend">
                    {c.series.map((s) => (
                      <span key={s.field} className="chart-legend-item">
                        {c.series.length > 1 && <span className="line-key" style={{ background: s.color }} />}
                        {c.series.length > 1 && <span>{s.label}</span>}
                        <strong>{formatValue(c.unit, latest(points, s.field))}</strong>
                      </span>
                    ))}
                  </div>
                </div>
                <LineChart
                  title={c.title}
                  unit={c.unit}
                  times={times}
                  series={series}
                  domain={[start, end]}
                  minMax={c.minMax}
                  gapMs={gapMs}
                  markers={markers}
                />
              </div>
            );
          })}
        </div>
      )}

      {points.length > 0 && asTable && (
        <div className="table-scroll">
          <table className="stats-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>CPU</th>
                <th>Memory</th>
                <th>Net received</th>
                <th>Net sent</th>
                <th>Disk read</th>
                <th>Disk write</th>
              </tr>
            </thead>
            <tbody>
              {points
                .slice(-TABLE_ROWS)
                .reverse()
                .map((p) => (
                  <tr key={p.t}>
                    <td>{longRange ? new Date(p.t).toLocaleString() : new Date(p.t).toLocaleTimeString()}</td>
                    <td>{formatValue("percent", p.cpu_percent)}</td>
                    <td>{formatValue("mb", p.memory_usage_mb)}</td>
                    <td>{formatValue("bps", p.net_rx_bps)}</td>
                    <td>{formatValue("bps", p.net_tx_bps)}</td>
                    <td>{formatValue("bps", p.block_read_bps)}</td>
                    <td>{formatValue("bps", p.block_write_bps)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
          <p className="hint">
            Latest {Math.min(TABLE_ROWS, points.length)} readings, newest first
            {data && data.step_seconds > 5 ? `, each averaged over ${formatStep(data.step_seconds)}` : ""}.
          </p>
        </div>
      )}

      {restarts.length > 0 && (
        <div className="restart-summary">
          <span className="restart-key">
            <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
              <g className="chart-marker">
                <circle cx="8" cy="8" r="7" />
                <RestartGlyph cx={8} cy={8} />
              </g>
            </svg>
            Restarts by ACR-Win in this range
          </span>
          <ul className="restart-list">
            {[...restarts].reverse().map((r) => (
              <li key={r.incident_id} className={r.succeeded ? "" : "failed"}>
                <strong>{longRange ? new Date(r.t).toLocaleString() : new Date(r.t).toLocaleTimeString()}</strong>
                {" · "}
                {r.succeeded ? "Restarted" : "Restart failed"} because of {restartReason(r.reason).replace(/^./, (c) => c.toLowerCase())}
                {" · "}incident #{r.incident_id}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

function formatStep(seconds: number): string {
  if (seconds < 60) return `${seconds} seconds`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} minutes`;
  return `${+(seconds / 3600).toFixed(1)} hours`;
}
