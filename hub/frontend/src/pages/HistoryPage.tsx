import { useState } from "react";
import type { Incident, Organization, User } from "../api/types";
import { IncidentHistoryTable } from "../components/IncidentHistoryTable";
import { StatsPanel } from "../components/StatsPanel";
import { containerKey } from "../lib/containers";

const ALL = "all";
const UNASSIGNED = "unassigned";

interface Props {
  user: User;
  incidents: Incident[];
  orgs: Organization[];
}

/** Incident history with an organisation filter that scopes both the tiles and the table. */
export function HistoryPage({ user, incidents, orgs }: Props) {
  const isSuper = user.role === "super";
  // "Show all" on an org page links here as /history?org=<id>, pre-filtered to that org.
  const [scope, setScope] = useState<string>(
    () => new URLSearchParams(window.location.search).get("org") ?? ALL,
  );

  const keysFor = (org: Organization) =>
    new Set(org.apps.flatMap((a) => a.containers.map((c) => containerKey(c.agent_id, c.container_name))));
  const assigned = new Set(orgs.flatMap((o) => [...keysFor(o)]));

  const selectedOrg = orgs.find((o) => String(o.id) === scope);
  let shown = incidents;
  let label = isSuper ? "All organisations" : "All your organisations";
  if (selectedOrg) {
    const keys = keysFor(selectedOrg);
    shown = incidents.filter((i) => keys.has(containerKey(i.agent_id, i.container_name)));
    label = selectedOrg.name;
  } else if (scope === UNASSIGNED) {
    shown = incidents.filter((i) => !assigned.has(containerKey(i.agent_id, i.container_name)));
    label = "Unassigned containers";
  }

  return (
    <>
      <div className="org-header">
        <div className="page-heading">
          <h2>History</h2>
          <p className="hint">
            {isSuper ? "Every incident across all agents." : "Incidents on containers in your organisations."}
          </p>
        </div>
        <select value={scope} onChange={(e) => setScope(e.target.value)} aria-label="Filter by organisation">
          <option value={ALL}>{isSuper ? "All organisations" : "All your organisations"}</option>
          {orgs.map((o) => (
            <option key={o.id} value={String(o.id)}>
              {o.name}
            </option>
          ))}
          {isSuper && <option value={UNASSIGNED}>Unassigned containers</option>}
        </select>
      </div>
      <StatsPanel
        incidents={shown}
        title={`${label} · overview`}
        subtitle={`${shown.length} incident${shown.length === 1 ? "" : "s"} in scope`}
      />
      <IncidentHistoryTable incidents={shown} title={`${label} · incidents`} />
    </>
  );
}
