import { useState } from "react";
import { createOrg } from "../api/client";
import type { ContainerSnapshot, Organization, User } from "../api/types";
import { NameDescriptionModal } from "../components/Modal";
import { containerKey, containerState } from "../lib/containers";
import { onLinkClick } from "../lib/router";

interface Props {
  user: User;
  orgs: Organization[];
  containers: ContainerSnapshot[];
  loaded: boolean;
  onChanged: () => void;
}

/** Landing page: one tile per organisation the user can see, plus a create tile for super users. */
export function OrgsHome({ user, orgs, containers, loaded, onChanged }: Props) {
  const [creating, setCreating] = useState(false);
  const isSuper = user.role === "super";
  const snapshots = new Map(containers.map((c) => [containerKey(c.agent_id, c.name), c]));

  return (
    <>
      <div className="page-heading">
        <h2>Organisations</h2>
        <p className="hint">
          {isSuper
            ? "Group containers into organisations and apps. Click an organisation to manage it."
            : "Organisations you have access to. Click one to see its containers and logs."}
        </p>
      </div>

      {loaded && orgs.length === 0 && !isSuper ? (
        <div className="panel empty-state">
          <div className="empty-title">No organisations yet</div>
          <div className="hint">You haven't been given access to any organisation. Ask a super user to add you.</div>
        </div>
      ) : (
        <div className="org-grid">
          {orgs.map((org) => {
            const refs = org.apps.flatMap((a) => a.containers);
            const states = refs.map((r) => containerState(snapshots.get(containerKey(r.agent_id, r.container_name))));
            const ok = states.filter((s) => s === "ok").length;
            const starting = states.filter((s) => s === "starting").length;
            const unhealthy = states.filter((s) => s === "unhealthy").length;
            const down = states.filter((s) => s === "down" || s === "unknown").length;
            const href = `/orgs/${org.id}`;
            return (
              <a key={org.id} className="org-card" href={href} onClick={onLinkClick(href)}>
                <div className="org-name">{org.name}</div>
                <div className="org-description">{org.description || <span className="hint">No description</span>}</div>
                <div className="org-footer">
                  <span className="org-meta">
                    {org.apps.length} app{org.apps.length === 1 ? "" : "s"} · {refs.length} container
                    {refs.length === 1 ? "" : "s"}
                  </span>
                  <span className="org-health">
                    {refs.length === 0 ? (
                      <span className="hint">—</span>
                    ) : (
                      <>
                        <span style={{ color: "var(--ok)" }}>● {ok}</span>
                        {starting > 0 && <span style={{ color: "var(--warn)" }}>● {starting} starting</span>}
                        {unhealthy > 0 && <span style={{ color: "var(--crit)" }}>● {unhealthy} unhealthy</span>}
                        {down > 0 && <span style={{ color: "var(--crit)" }}>● {down} down</span>}
                      </>
                    )}
                  </span>
                </div>
              </a>
            );
          })}

          {isSuper && (
            <button className="org-card create-card" onClick={() => setCreating(true)}>
              <span className="create-plus">+</span>
              <span>Create organisation</span>
            </button>
          )}
        </div>
      )}

      {creating && (
        <NameDescriptionModal
          title="Create organisation"
          submitLabel="Create"
          namePlaceholder="e.g. Acme"
          descriptionPlaceholder="What this organisation is, who owns it…"
          onClose={() => setCreating(false)}
          onSubmit={async (value) => {
            try {
              await createOrg(value);
              onChanged();
              return null;
            } catch (err) {
              return err instanceof Error ? err.message : String(err);
            }
          }}
        />
      )}
    </>
  );
}
