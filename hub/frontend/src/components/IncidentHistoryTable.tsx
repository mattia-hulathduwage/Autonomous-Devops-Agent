import { Fragment, useState } from "react";
import type { Incident } from "../api/types";
import { StatusBadge } from "./StatusBadge";
import { ActionLabel } from "./ActionLabel";
import { CommandBox } from "./CommandBox";
import { whatWillRun } from "../api/whitelist";
import { onLinkClick } from "../lib/router";

export function IncidentHistoryTable({
  incidents,
  title = "Incident History",
  limit,
  moreHref,
}: {
  incidents: Incident[];
  title?: string;
  /** Show at most this many rows; with `moreHref`, the last row links to the rest. */
  limit?: number;
  moreHref?: string;
}) {
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const shown = limit !== undefined ? incidents.slice(0, limit) : incidents;
  const hidden = incidents.length - shown.length;

  return (
    <section className="panel">
      <h2>{title}</h2>
      {incidents.length === 0 ? (
        <div className="empty">No incidents recorded yet.</div>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Time</th>
              <th>Container</th>
              <th>Tier</th>
              <th>Action</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((i) => {
              const expanded = expandedId === i.id;
              return (
                <Fragment key={i.id}>
                  <tr onClick={() => setExpandedId(expanded ? null : i.id)} style={{ cursor: "pointer" }}>
                    <td className="log">{new Date(i.detected_at).toLocaleString()}</td>
                    <td>{i.container_name}</td>
                    <td style={{ color: "var(--muted)", fontSize: 11 }}>{i.diagnosis_tier}</td>
                    <td>
                      <ActionLabel action={i.action} />
                    </td>
                    <td>
                      <StatusBadge status={i.status} />
                    </td>
                  </tr>
                  {expanded && (
                    <tr>
                      <td colSpan={5} style={{ background: "var(--bg)" }}>
                        <div style={{ display: "grid", gap: 8 }}>
                          <div>
                            <strong style={{ fontSize: 12 }}>Reasoning: </strong>
                            <span className="log">{i.reasoning || "—"}</span>
                          </div>
                          {i.fix_description && (
                            <div>
                              <strong style={{ fontSize: 12 }}>What the fix does (written by AI): </strong>
                              <span className="log">{i.fix_description}</span>
                            </div>
                          )}
                          {whatWillRun(i.action, i.command) && (
                            <div>
                              <strong style={{ fontSize: 12 }}>
                                {i.status === "succeeded" || i.status === "failed" ? "Command: " : "Proposed command: "}
                              </strong>
                              <CommandBox action={i.action} command={i.command} />
                            </div>
                          )}
                          <div>
                            <strong style={{ fontSize: 12 }}>Log snippet: </strong>
                            <div className="log" style={{ maxWidth: "none" }}>
                              {i.log_snippet || "—"}
                            </div>
                          </div>
                          <div>
                            <strong style={{ fontSize: 12 }}>Outcome: </strong>
                            <span className="log">{i.outcome_detail || "—"}</span>
                          </div>
                          {i.resolved_at && (
                            <div>
                              <strong style={{ fontSize: 12 }}>Resolved at: </strong>
                              <span className="log">{new Date(i.resolved_at).toLocaleString()}</span>
                            </div>
                          )}
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
            {hidden > 0 && moreHref && (
              <tr>
                <td colSpan={5} style={{ textAlign: "center" }}>
                  <a href={moreHref} onClick={onLinkClick(moreHref)}>
                    Show all {incidents.length} incidents in History →
                  </a>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}
    </section>
  );
}
