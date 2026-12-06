import type { ContainerSnapshot, Organization } from "../api/types";
import { addContainerToApp } from "../api/client";
import { ContainerTable, type ContainerRow } from "../components/ContainersPanel";
import { containerKey } from "../lib/containers";
import { useMutation } from "../lib/useMutation";

interface Props {
  orgs: Organization[];
  containers: ContainerSnapshot[];
  onChanged: () => void;
}

/** Super users only: containers the agents report that aren't in any app yet. */
export function UnassignedPage({ orgs, containers, onChanged }: Props) {
  const { busy, error, run } = useMutation(onChanged);
  const assigned = new Set(
    orgs.flatMap((o) => o.apps.flatMap((a) => a.containers.map((c) => containerKey(c.agent_id, c.container_name)))),
  );
  const rows: ContainerRow[] = containers
    .filter((c) => !assigned.has(containerKey(c.agent_id, c.name)))
    .map((c) => ({ ref: { agent_id: c.agent_id, container_name: c.name }, snap: c }));
  const hasApps = orgs.some((o) => o.apps.length > 0);

  return (
    <>
      <div className="page-heading">
        <h2>Unassigned containers</h2>
        <p className="hint">
          Containers the agents report that aren't in any app yet. Only super users can see these until they're
          assigned.
        </p>
      </div>
      <section className="panel">
        {error && <div className="form-error">{error}</div>}
        <ContainerTable
          rows={rows}
          emptyText="Every reported container belongs to an app."
          renderActions={(ref) => (
            <select
              value=""
              disabled={busy || !hasApps}
              title={hasApps ? "Assign to an app" : "Create an organisation and an app first"}
              onChange={(e) => {
                const appId = Number(e.target.value);
                if (appId) run(() => addContainerToApp(appId, ref));
              }}
            >
              <option value="">{hasApps ? "Assign to…" : "No apps yet"}</option>
              {orgs
                .filter((o) => o.apps.length > 0)
                .map((o) => (
                  <optgroup key={o.id} label={o.name}>
                    {o.apps.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                      </option>
                    ))}
                  </optgroup>
                ))}
            </select>
          )}
        />
      </section>
    </>
  );
}
