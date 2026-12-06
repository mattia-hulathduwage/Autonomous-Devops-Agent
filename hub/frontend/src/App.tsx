import { useState, type ReactNode } from "react";
import { getAgents, getContainers, getIncidents, getOrgs } from "./api/client";
import type { Agent, ContainerSnapshot, Incident, Organization, User } from "./api/types";
import { usePolling } from "./hooks/usePolling";
import { AgentBar } from "./components/AgentBar";
import { Sidebar } from "./components/Sidebar";
import { MenuIcon } from "./components/Icons";
import { ApprovalQueue } from "./components/ApprovalQueue";
import { usePath } from "./lib/router";
import { OrgPage } from "./pages/OrgPage";
import { OrgsHome } from "./pages/OrgsHome";
import { UnassignedPage } from "./pages/UnassignedPage";
import { UsersPage } from "./pages/UsersPage";
import { LogsPage } from "./pages/LogsPage";
import { HistoryPage } from "./pages/HistoryPage";
import { containerKey } from "./lib/containers";

const POLL_INTERVAL_MS = 5000;

async function fetchDashboardData(): Promise<{
  agents: Agent[];
  incidents: Incident[];
  containers: ContainerSnapshot[];
  orgs: Organization[];
}> {
  const [agents, incidents, containers, orgs] = await Promise.all([
    getAgents(),
    getIncidents(),
    getContainers(),
    getOrgs(),
  ]);
  return { agents, incidents, containers, orgs };
}

export default function App({ user, onSignOut }: { user: User; onSignOut: () => void }) {
  const path = usePath();
  const { data, error, refresh } = usePolling(fetchDashboardData, POLL_INTERVAL_MS);
  const isSuper = user.role === "super";
  const [expanded, setExpanded] = useState(() => {
    try {
      return localStorage.getItem("acrwin.sidebar") === "open";
    } catch {
      return false;
    }
  });
  const toggleSidebar = () => {
    const next = !expanded;
    setExpanded(next);
    try {
      localStorage.setItem("acrwin.sidebar", next ? "open" : "closed");
    } catch {
      // Storage blocked: the choice just won't survive a reload.
    }
  };

  const loaded = data !== null;
  const agents = data?.agents ?? [];
  const incidents = data?.incidents ?? [];
  const containers = data?.containers ?? [];
  const orgs = data?.orgs ?? [];

  const pendingCount = incidents.filter((i) => i.status === "pending_approval").length;
  const assigned = new Set(
    orgs.flatMap((o) => o.apps.flatMap((a) => a.containers.map((c) => containerKey(c.agent_id, c.container_name)))),
  );
  const unassignedCount = containers.filter((c) => !assigned.has(containerKey(c.agent_id, c.name))).length;

  const orgMatch = path.match(/^\/orgs\/(\d+)\/?$/);
  const logsMatch = path.match(/^\/logs\/([^/]+)\/([^/]+)\/?$/);
  const section = orgMatch || logsMatch || path === "/" ? "orgs" : path.replace(/^\/|\/$/g, "");

  let page: ReactNode;
  if (logsMatch) {
    page = (
      <LogsPage
        agentId={decodeURIComponent(logsMatch[1])}
        name={decodeURIComponent(logsMatch[2])}
        containers={containers}
        orgs={orgs}
        loaded={loaded}
      />
    );
  } else if (orgMatch) {
    const orgId = Number(orgMatch[1]);
    page = (
      <OrgPage
        user={user}
        org={orgs.find((o) => o.id === orgId)}
        orgs={orgs}
        containers={containers}
        incidents={incidents}
        loaded={loaded}
        onChanged={refresh}
      />
    );
  } else if (section === "history") {
    page = <HistoryPage user={user} incidents={incidents} orgs={orgs} />;
  } else if (section === "approvals" && isSuper) {
    page = (
      <>
        <div className="page-heading">
          <h2>Approvals</h2>
          <p className="hint">Fixes the system won't run on its own. Approve or reject each one.</p>
        </div>
        <ApprovalQueue incidents={incidents} onDecided={refresh} />
      </>
    );
  } else if (section === "unassigned" && isSuper) {
    page = <UnassignedPage orgs={orgs} containers={containers} onChanged={refresh} />;
  } else if (section === "users" && isSuper) {
    page = <UsersPage me={user} orgs={orgs} />;
  } else {
    page = <OrgsHome user={user} orgs={orgs} containers={containers} loaded={loaded} onChanged={refresh} />;
  }

  return (
    <div className={`app-shell${expanded ? " sidebar-open" : ""}`}>
      <Sidebar
        section={section}
        isSuper={isSuper}
        pendingCount={pendingCount}
        unassignedCount={unassignedCount}
        expanded={expanded}
        onSignOut={onSignOut}
      />

      <div className="app-body">
        <header className="topbar">
          <button
            type="button"
            className="icon-button"
            onClick={toggleSidebar}
            title={expanded ? "Collapse menu" : "Expand menu"}
            aria-label={expanded ? "Collapse menu" : "Expand menu"}
            aria-expanded={expanded}
          >
            <MenuIcon open={expanded} />
          </button>
          <div className="topbar-right">
            <AgentBar agents={agents} />
            <div className="topbar-user" title={`${user.username} (${isSuper ? "Super user" : "User"})`}>
              <span className="topbar-avatar">{user.username.slice(0, 1).toUpperCase()}</span>
              <span className="topbar-user-text">
                <span className="topbar-username">{user.username}</span>
                <span className={`role-badge ${user.role}`}>{isSuper ? "Super user" : "User"}</span>
              </span>
            </div>
          </div>
        </header>

        <main className="app-main">
          {error && (
            <div className="panel" style={{ borderColor: "var(--crit)", color: "var(--crit)" }}>
              Failed to reach the Hub: {error.message}
            </div>
          )}
          {page}
        </main>
      </div>
    </div>
  );
}
