import type { CSSProperties, ReactNode } from "react";
import type { ContainerRef, ContainerSnapshot } from "../api/types";
import { containerKey, containerState, logsPageUrl, STATE_COLOR, statusLabel } from "../lib/containers";
import { navigate } from "../lib/router";

function formatStarted(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (isNaN(date.getTime()) || date.getFullYear() <= 1) return "—";
  return date.toLocaleString();
}

function formatPercent(value: number | null | undefined): string {
  return value != null ? `${value.toFixed(1)}%` : "—";
}

function formatMemory(usageMb: number | null | undefined, percent: number | null | undefined): string {
  if (usageMb == null) return "—";
  const usage = usageMb >= 1024 ? `${(usageMb / 1024).toFixed(2)}GB` : `${usageMb.toFixed(1)}MB`;
  return percent != null ? `${usage} (${percent.toFixed(2)}%)` : usage;
}

export interface ContainerRow {
  ref: ContainerRef;
  /** Live snapshot from the agent; missing if the agent hasn't reported this container (e.g. it was removed). */
  snap?: ContainerSnapshot;
}

interface Props {
  rows: ContainerRow[];
  emptyText: string;
  /** Extra controls in the last column (e.g. remove / assign). Clicks there don't open the logs. */
  renderActions?: (ref: ContainerRef) => ReactNode;
}

/** Live container table. Clicking a row opens that container's live logs page. */
export function ContainerTable({ rows, emptyText, renderActions }: Props) {
  if (rows.length === 0) return <div className="empty">{emptyText}</div>;

  return (
    <table>
      <thead>
        <tr>
          <th></th>
          <th>Name</th>
          <th>Image</th>
          <th>Status</th>
          <th>CPU</th>
          <th>Memory</th>
          <th>Last started</th>
          {renderActions && <th></th>}
        </tr>
      </thead>
      <tbody>
        {rows.map(({ ref, snap }) => (
          <tr
            key={containerKey(ref.agent_id, ref.container_name)}
            className="clickable"
            onClick={(e) => {
              const url = logsPageUrl(ref.agent_id, ref.container_name);
              // Ctrl/Cmd/middle-click keeps the usual "open in new tab" escape hatch.
              if (e.ctrlKey || e.metaKey || e.button === 1) window.open(url, "_blank", "noopener");
              else navigate(url);
            }}
            onAuxClick={(e) => {
              if (e.button === 1) window.open(logsPageUrl(ref.agent_id, ref.container_name), "_blank", "noopener");
            }}
            title="View live logs"
          >
            <td>
              <span
                className={`status-dot${snap?.status === "running" ? " pulse" : ""}`}
                style={{ "--dot": STATE_COLOR[containerState(snap)] } as CSSProperties}
                title={snap ? statusLabel(snap) : "Not reported"}
              />
            </td>
            <td>{ref.container_name}</td>
            <td className="log">{snap?.image ?? "—"}</td>
            <td
              style={{
                color: ["unhealthy", "starting", "down"].includes(containerState(snap))
                  ? STATE_COLOR[containerState(snap)]
                  : "var(--muted)",
                fontSize: 11,
              }}
            >
              {snap ? statusLabel(snap) : "not reported"}
            </td>
            <td>{formatPercent(snap?.cpu_percent)}</td>
            <td>{formatMemory(snap?.memory_usage_mb, snap?.memory_percent)}</td>
            <td>{formatStarted(snap?.started_at)}</td>
            {renderActions && (
              <td onClick={(e) => e.stopPropagation()} style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                {renderActions(ref)}
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
