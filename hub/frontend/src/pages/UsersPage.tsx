import { useState, type FormEvent } from "react";
import { createUser, deleteUser, updateUser } from "../api/client";
import type { Organization, Role, User } from "../api/types";
import { Modal } from "../components/Modal";
import { onLinkClick } from "../lib/router";
import { useUsers } from "../lib/useUsers";

const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));

function OrgCheckboxes({
  orgs,
  selected,
  onChange,
}: {
  orgs: Organization[];
  selected: number[];
  onChange: (ids: number[]) => void;
}) {
  if (orgs.length === 0) return <span className="hint">No organisations yet. Create one first.</span>;
  return (
    <div className="checkbox-list">
      {orgs.map((o) => (
        <label key={o.id}>
          <input
            type="checkbox"
            checked={selected.includes(o.id)}
            onChange={(e) => onChange(e.target.checked ? [...selected, o.id] : selected.filter((id) => id !== o.id))}
          />
          {o.name}
        </label>
      ))}
    </div>
  );
}

function AddUserModal({
  orgs,
  onClose,
  onCreated,
}: {
  orgs: Organization[];
  onClose: () => void;
  onCreated: () => void;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("user");
  const [orgIds, setOrgIds] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await createUser({ username: username.trim(), password, role, org_ids: role === "super" ? [] : orgIds });
      onCreated();
      onClose();
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  };

  return (
    <Modal title="Add user" onClose={onClose}>
      <form className="modal-form" onSubmit={submit}>
        <label>
          Username
          <input value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="off" maxLength={60} />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="At least 8 characters"
            autoComplete="new-password"
          />
        </label>
        <label>
          Role
          <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
            <option value="user">User</option>
            <option value="super">Super user</option>
          </select>
        </label>
        {role === "user" ? (
          <div>
            <div className="field-label">Organisations</div>
            <OrgCheckboxes orgs={orgs} selected={orgIds} onChange={setOrgIds} />
          </div>
        ) : (
          <div className="hint">
            Super users see every organisation, manage organisations and users, and receive approval requests.
          </div>
        )}
        {error && <div className="form-error">{error}</div>}
        <div className="modal-actions">
          <button type="button" className="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="action" disabled={busy || !username.trim() || !password}>
            {busy ? "Creating…" : "Create user"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function EditUserModal({
  user,
  isSelf,
  onClose,
  onSaved,
}: {
  user: User;
  isSelf: boolean;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [role, setRole] = useState<Role>(user.role);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await updateUser(user.id, { role, ...(password ? { password } : {}) });
      onSaved();
      onClose();
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  };

  return (
    <Modal title={`Edit ${user.username}`} onClose={onClose}>
      <form className="modal-form" onSubmit={submit}>
        <label>
          Role
          <select value={role} onChange={(e) => setRole(e.target.value as Role)} disabled={isSelf}>
            <option value="user">User</option>
            <option value="super">Super user</option>
          </select>
          {isSelf && <span className="hint">You can't change your own role.</span>}
        </label>
        {role === "super" && user.role === "user" && user.org_ids.length > 0 && (
          <div className="hint">Super users see every organisation; their current assignments are kept but unused.</div>
        )}
        <label>
          New password
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Leave blank to keep the current one"
            autoComplete="new-password"
          />
          {!isSelf && password && <span className="hint">They'll be signed out everywhere.</span>}
        </label>
        {error && <div className="form-error">{error}</div>}
        <div className="modal-actions">
          <button type="button" className="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" className="action" disabled={busy || (role === user.role && !password)}>
            {busy ? "Saving…" : "Save"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function UsersPage({ me, orgs }: { me: User; orgs: Organization[] }) {
  const { users, loaded, error: loadError, reload } = useUsers();
  const [query, setQuery] = useState("");
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<User | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const orgName = new Map(orgs.map((o) => [o.id, o.name]));

  const setOrgs = async (u: User, orgIds: number[]) => {
    setBusyId(u.id);
    setError(null);
    try {
      await updateUser(u.id, { org_ids: orgIds });
      await reload();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusyId(null);
    }
  };

  const remove = async (u: User) => {
    if (!window.confirm(`Delete user "${u.username}"? They'll be signed out immediately.`)) return;
    setBusyId(u.id);
    setError(null);
    try {
      await deleteUser(u.id);
      await reload();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusyId(null);
    }
  };

  const q = query.trim().toLowerCase();
  const visible = users.filter(
    (u) =>
      !q || u.username.toLowerCase().includes(q) || u.org_ids.some((id) => orgName.get(id)?.toLowerCase().includes(q)),
  );
  const superCount = users.filter((u) => u.role === "super").length;
  const noAccess = users.filter((u) => u.role === "user" && u.org_ids.filter((id) => orgName.has(id)).length === 0);

  return (
    <>
      <div className="org-header">
        <div className="page-heading">
          <h2>User management</h2>
          <p className="hint">Create accounts and choose which organisations each user can see.</p>
        </div>
        <button className="action" onClick={() => setAdding(true)}>
          + Add user
        </button>
      </div>

      <div className="kpi-grid">
        <div className="kpi-tile">
          <div className="value">{users.length}</div>
          <div className="label">Users</div>
        </div>
        <div className="kpi-tile">
          <div className="value">{superCount}</div>
          <div className="label">Super users</div>
        </div>
        <div className="kpi-tile">
          <div className="value" style={{ color: noAccess.length ? "var(--warn)" : undefined }}>
            {noAccess.length}
          </div>
          <div className="label">Users with no organisation</div>
        </div>
      </div>

      <section className="panel">
        <div className="panel-toolbar">
          <h2 style={{ margin: 0 }}>All users</h2>
          <input
            className="search"
            type="search"
            placeholder="Search by user or organisation"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>

        {(loadError || error) && <div className="form-error">{loadError || error}</div>}

        {!loaded ? (
          <div className="empty">Loading…</div>
        ) : visible.length === 0 ? (
          <div className="empty">{q ? "No users match your search." : "No users yet."}</div>
        ) : (
          <table className="users-table">
            <thead>
              <tr>
                <th>User</th>
                <th>Role</th>
                <th>Organisations</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {visible.map((u) => {
                const busy = busyId === u.id;
                const assigned = u.org_ids.filter((id) => orgName.has(id));
                const assignable = orgs.filter((o) => !assigned.includes(o.id));
                return (
                  <tr key={u.id}>
                    <td>
                      <div className="user-cell">
                        <span className="avatar">{u.username.slice(0, 1).toUpperCase()}</span>
                        <span>
                          {u.username}
                          {u.id === me.id && <span className="hint"> (you)</span>}
                        </span>
                      </div>
                    </td>
                    <td>
                      <span className={`role-badge ${u.role}`}>{u.role === "super" ? "Super user" : "User"}</span>
                    </td>
                    <td>
                      {u.role === "super" ? (
                        <span className="hint">All organisations</span>
                      ) : (
                        <div className="chip-list">
                          {assigned.length === 0 && <span className="chip warn">No access</span>}
                          {assigned.map((id) => (
                            <span className="chip" key={id}>
                              <a href={`/orgs/${id}`} onClick={onLinkClick(`/orgs/${id}`)}>
                                {orgName.get(id)}
                              </a>
                              <button
                                className="chip-remove"
                                disabled={busy}
                                title={`Remove access to ${orgName.get(id)}`}
                                onClick={() =>
                                  setOrgs(
                                    u,
                                    assigned.filter((x) => x !== id),
                                  )
                                }
                              >
                                ✕
                              </button>
                            </span>
                          ))}
                          {assignable.length > 0 && (
                            <select
                              className="chip-add"
                              value=""
                              disabled={busy}
                              onChange={(e) => {
                                const id = Number(e.target.value);
                                if (id) setOrgs(u, [...assigned, id]);
                              }}
                            >
                              <option value="">+ Assign…</option>
                              {assignable.map((o) => (
                                <option key={o.id} value={o.id}>
                                  {o.name}
                                </option>
                              ))}
                            </select>
                          )}
                        </div>
                      )}
                    </td>
                    <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      <button className="secondary" disabled={busy} onClick={() => setEditing(u)}>
                        Edit
                      </button>
                      {u.id !== me.id && (
                        <button className="reject" disabled={busy} onClick={() => remove(u)}>
                          Delete
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>

      {adding && <AddUserModal orgs={orgs} onClose={() => setAdding(false)} onCreated={reload} />}
      {editing && (
        <EditUserModal user={editing} isSelf={editing.id === me.id} onClose={() => setEditing(null)} onSaved={reload} />
      )}
    </>
  );
}
