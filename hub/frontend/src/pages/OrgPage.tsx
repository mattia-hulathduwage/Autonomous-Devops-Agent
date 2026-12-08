import { useState } from "react";
import {
  addContainerToApp,
  createApp,
  deleteApp,
  deleteOrg,
  removeContainerFromApp,
  updateApp,
  updateOrg,
} from "../api/client";
import type { ContainerRef, ContainerSnapshot, Incident, Organization, OrgApp, User } from "../api/types";
import { ContainerTable, type ContainerRow } from "../components/ContainersPanel";
import { IncidentHistoryTable } from "../components/IncidentHistoryTable";
import { NameDescriptionModal } from "../components/Modal";
import { OrgMembers } from "../components/OrgMembers";
import { StatsPanel } from "../components/StatsPanel";
import { containerKey } from "../lib/containers";
import { navigate, onLinkClick } from "../lib/router";
import { useMutation } from "../lib/useMutation";

interface Props {
  user: User;
  org: Organization | undefined;
  orgs: Organization[];
  containers: ContainerSnapshot[];
  incidents: Incident[];
  loaded: boolean;
  onChanged: () => void;
}

type Dialog = { kind: "editOrg" } | { kind: "newApp" } | { kind: "editApp"; app: OrgApp } | null;

const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));

export function OrgPage({ user, org, orgs, containers, incidents, loaded, onChanged }: Props) {
  const [dialog, setDialog] = useState<Dialog>(null);
  const { busy, error, run } = useMutation(onChanged);
  const isSuper = user.role === "super";

  if (!org) {
    return (
      <>
        <Breadcrumb name={loaded ? "Not found" : "…"} />
        {loaded && (
          <div className="panel empty-state">
            <div className="empty-title">Organisation not found</div>
            <div className="hint">It may have been deleted, or you don't have access to it.</div>
          </div>
        )}
      </>
    );
  }

  const snapshots = new Map(containers.map((c) => [containerKey(c.agent_id, c.name), c]));
  const rowsFor = (refs: ContainerRef[]): ContainerRow[] =>
    refs.map((ref) => ({ ref, snap: snapshots.get(containerKey(ref.agent_id, ref.container_name)) }));

  const orgKeys = new Set(org.apps.flatMap((a) => a.containers.map((c) => containerKey(c.agent_id, c.container_name))));
  const orgIncidents = incidents.filter((i) => orgKeys.has(containerKey(i.agent_id, i.container_name)));
  const pendingHere = orgIncidents.filter((i) => i.status === "pending_approval").length;

  const assignedAnywhere = new Set(
    orgs.flatMap((o) => o.apps.flatMap((a) => a.containers.map((c) => containerKey(c.agent_id, c.container_name)))),
  );
  const unassigned = containers.filter((c) => !assignedAnywhere.has(containerKey(c.agent_id, c.name)));

  const saveWith = (fn: () => Promise<unknown>) => async () => {
    try {
      await fn();
      onChanged();
      return null;
    } catch (err) {
      return errorText(err);
    }
  };

  return (
    <>
      <Breadcrumb name={org.name} />

      <div className="org-header">
        <div>
          <h2 className="org-title">{org.name}</h2>
          {org.description && <p className="org-header-description">{org.description}</p>}
        </div>
        {isSuper && (
          <div className="button-row">
            <button className="secondary" onClick={() => setDialog({ kind: "editOrg" })}>
              Edit
            </button>
            <button
              className="reject"
              disabled={busy}
              onClick={async () => {
                if (
                  window.confirm(
                    `Delete organisation "${org.name}"? Its apps are deleted too. The containers keep running and become unassigned.`,
                  ) &&
                  (await run(() => deleteOrg(org.id)))
                )
                  navigate("/");
              }}
            >
              Delete
            </button>
          </div>
        )}
      </div>

      {isSuper && pendingHere > 0 && (
        <a className="notice" href="/approvals" onClick={onLinkClick("/approvals")}>
          {pendingHere} incident{pendingHere === 1 ? "" : "s"} in this organisation {pendingHere === 1 ? "is" : "are"}{" "}
          waiting for approval →
        </a>
      )}

      {error && <div className="form-error">{error}</div>}

      <StatsPanel
        incidents={orgIncidents}
        title={`${org.name} · overview`}
        subtitle={`Incidents on the ${orgKeys.size} container${orgKeys.size === 1 ? "" : "s"} in ${org.name}'s apps. Other organisations aren't counted.`}
      />

      <section className="panel">
        <div className="panel-toolbar">
          <h2 style={{ margin: 0 }}>Apps</h2>
          {isSuper && (
            <button className="action" onClick={() => setDialog({ kind: "newApp" })}>
              + New app
            </button>
          )}
        </div>

        {org.apps.length === 0 && (
          <div className="empty">
            {isSuper ? "No apps yet. Create one, then add containers to it." : "This organisation has no apps yet."}
          </div>
        )}

        {org.apps.map((app) => (
          <div className="app-block" key={app.id}>
            <div className="app-block-header">
              <div>
                <h3>{app.name}</h3>
                {app.description && <div className="hint">{app.description}</div>}
              </div>
              {isSuper && (
                <div className="button-row">
                  <select
                    value=""
                    disabled={busy || unassigned.length === 0}
                    onChange={(e) => {
                      const c = unassigned.find((u) => containerKey(u.agent_id, u.name) === e.target.value);
                      if (c) run(() => addContainerToApp(app.id, { agent_id: c.agent_id, container_name: c.name }));
                    }}
                  >
                    <option value="">{unassigned.length ? "+ Add container…" : "No unassigned containers"}</option>
                    {unassigned.map((c) => (
                      <option key={containerKey(c.agent_id, c.name)} value={containerKey(c.agent_id, c.name)}>
                        {c.name} ({c.agent_id})
                      </option>
                    ))}
                  </select>
                  <button className="secondary" onClick={() => setDialog({ kind: "editApp", app })}>
                    Edit
                  </button>
                  <button
                    className="reject"
                    disabled={busy}
                    onClick={() => {
                      if (window.confirm(`Delete app "${app.name}"? Its containers become unassigned.`))
                        run(() => deleteApp(app.id));
                    }}
                  >
                    Delete
                  </button>
                </div>
              )}
            </div>
            <ContainerTable
              rows={rowsFor(app.containers)}
              emptyText={isSuper ? "No containers yet. Use “+ Add container…” above." : "No containers in this app."}
              renderActions={
                isSuper
                  ? (ref) => (
                      <button
                        className="secondary small"
                        disabled={busy}
                        title="Remove from this app"
                        onClick={() => run(() => removeContainerFromApp(app.id, ref))}
                      >
                        Remove
                      </button>
                    )
                  : undefined
              }
            />
          </div>
        ))}
      </section>

      {isSuper && <OrgMembers org={org} />}

      <IncidentHistoryTable
        incidents={orgIncidents}
        title="Recent incidents"
        limit={10}
        moreHref={`/history?org=${org.id}`}
      />

      {dialog?.kind === "editOrg" && (
        <NameDescriptionModal
          title="Edit organisation"
          submitLabel="Save"
          namePlaceholder="e.g. Acme"
          descriptionPlaceholder="What this organisation is, who owns it…"
          initial={{ name: org.name, description: org.description }}
          onClose={() => setDialog(null)}
          onSubmit={(value) => saveWith(() => updateOrg(org.id, value))()}
        />
      )}
      {dialog?.kind === "newApp" && (
        <NameDescriptionModal
          title={`New app in ${org.name}`}
          submitLabel="Create"
          namePlaceholder="e.g. billing"
          descriptionPlaceholder="What this app does…"
          onClose={() => setDialog(null)}
          onSubmit={(value) => saveWith(() => createApp(org.id, value))()}
        />
      )}
      {dialog?.kind === "editApp" && (
        <NameDescriptionModal
          title="Edit app"
          submitLabel="Save"
          namePlaceholder="e.g. billing"
          descriptionPlaceholder="What this app does…"
          initial={{ name: dialog.app.name, description: dialog.app.description }}
          onClose={() => setDialog(null)}
          onSubmit={(value) => saveWith(() => updateApp(dialog.app.id, value))()}
        />
      )}
    </>
  );
}

function Breadcrumb({ name }: { name: string }) {
  return (
    <nav className="breadcrumb">
      <a href="/" onClick={onLinkClick("/")}>
        Organisations
      </a>
      <span>/</span>
      <span>{name}</span>
    </nav>
  );
}
