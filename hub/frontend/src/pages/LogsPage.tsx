import { useEffect } from "react";
import type { ContainerSnapshot, Organization } from "../api/types";
import { LogViewer } from "../components/LogViewer";
import { ResourceCharts } from "../components/ResourceCharts";
import { containerState, STATE_COLOR, statusLabel } from "../lib/containers";
import { navigate, onLinkClick } from "../lib/router";

function formatStarted(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (isNaN(date.getTime()) || date.getFullYear() <= 1) return "—";
  return date.toLocaleString();
}

interface Props {
  agentId: string;
  name: string;
  containers: ContainerSnapshot[];
  orgs: Organization[];
  loaded: boolean;
}

/** One container: resource usage charts and live logs, shown inside the dashboard shell. */
export function LogsPage({ agentId, name, containers, orgs, loaded }: Props) {
  const container = containers.find((c) => c.agent_id === agentId && c.name === name);

  // Which organisation/app this container belongs to, for the breadcrumb.
  let home: { orgId: number; orgName: string; appName: string } | null = null;
  for (const org of orgs) {
    for (const app of org.apps) {
      if (app.containers.some((c) => c.agent_id === agentId && c.container_name === name)) {
        home = { orgId: org.id, orgName: org.name, appName: app.name };
      }
    }
  }

  useEffect(() => {
    const previous = document.title;
    document.title = `${name} · ACR-Win`;
    return () => {
      document.title = previous;
    };
  }, [name]);

  const goBack = () => {
    // Came here from inside the dashboard: real Back. Opened directly: go to the container's org (or home).
    if (window.history.state?.inApp) window.history.back();
    else navigate(home ? `/orgs/${home.orgId}` : "/");
  };

  return (
    <>
      <nav className="breadcrumb">
        <a href="/" onClick={onLinkClick("/")}>
          Organisations
        </a>
        {home && (
          <>
            <span>/</span>
            <a href={`/orgs/${home.orgId}`} onClick={onLinkClick(`/orgs/${home.orgId}`)}>
              {home.orgName}
            </a>
            <span>/</span>
            <span>{home.appName}</span>
          </>
        )}
        <span>/</span>
        <span>{name}</span>
      </nav>

      <div className="org-header">
        <div>
          <h2 className="org-title">
            {name}
          </h2>
          <div className="container-meta" style={{ marginTop: 10 }}>
            <span>
              Status
              <strong
                style={{
                  color: container ? STATE_COLOR[containerState(container)] : undefined,
                }}
              >
                {container ? statusLabel(container) : loaded ? "not reported" : "…"}
              </strong>
            </span>
            <span>
              Image<strong>{container?.image ?? "—"}</strong>
            </span>
            <span>
              Agent<strong>{agentId}</strong>
            </span>
            <span>
              Last started<strong>{formatStarted(container?.started_at)}</strong>
            </span>
          </div>
        </div>
        <button className="secondary" onClick={goBack}>
          ← Back
        </button>
      </div>

      <ResourceCharts
        key={`stats:${agentId}/${name}`}
        agentId={agentId}
        name={name}
        running={container?.status === "running"}
      />

      <LogViewer key={`${agentId}/${name}`} agentId={agentId} name={name} />
    </>
  );
}
