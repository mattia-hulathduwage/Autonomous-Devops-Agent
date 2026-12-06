import { useState } from "react";
import { updateUser } from "../api/client";
import type { Organization } from "../api/types";
import { onLinkClick } from "../lib/router";
import { useUsers } from "../lib/useUsers";

/** Super users only: who can see this organisation, with quick add/remove. */
export function OrgMembers({ org }: { org: Organization }) {
  const { users, loaded, error: loadError, reload } = useUsers();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const members = users.filter((u) => u.role === "user" && u.org_ids.includes(org.id));
  const candidates = users.filter((u) => u.role === "user" && !u.org_ids.includes(org.id));
  const superCount = users.filter((u) => u.role === "super").length;

  const change = async (userId: number, orgIds: number[]) => {
    setBusy(true);
    setError(null);
    try {
      await updateUser(userId, { org_ids: orgIds });
      await reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel">
      <div className="panel-toolbar">
        <h2 style={{ margin: 0 }}>Members</h2>
        <select
          value=""
          disabled={busy || candidates.length === 0}
          onChange={(e) => {
            const u = candidates.find((c) => c.id === Number(e.target.value));
            if (u) change(u.id, [...u.org_ids, org.id]);
          }}
        >
          <option value="">{candidates.length ? "+ Add member…" : "No other users to add"}</option>
          {candidates.map((u) => (
            <option key={u.id} value={u.id}>
              {u.username}
            </option>
          ))}
        </select>
      </div>

      {(loadError || error) && <div className="form-error">{loadError || error}</div>}

      {!loaded ? (
        <div className="empty">Loading…</div>
      ) : members.length === 0 ? (
        <div className="empty">No users have access to this organisation yet.</div>
      ) : (
        <div className="chip-list">
          {members.map((u) => (
            <span className="chip" key={u.id}>
              <span className="avatar small">{u.username.slice(0, 1).toUpperCase()}</span>
              {u.username}
              <button
                className="chip-remove"
                disabled={busy}
                title={`Remove ${u.username} from ${org.name}`}
                onClick={() =>
                  change(
                    u.id,
                    u.org_ids.filter((id) => id !== org.id),
                  )
                }
              >
                ✕
              </button>
            </span>
          ))}
        </div>
      )}

      <p className="hint" style={{ margin: "12px 0 0" }}>
        {superCount} super user{superCount === 1 ? "" : "s"} can also see this organisation.{" "}
        <a href="/users" onClick={onLinkClick("/users")} style={{ color: "var(--accent)" }}>
          Manage users →
        </a>
      </p>
    </section>
  );
}
