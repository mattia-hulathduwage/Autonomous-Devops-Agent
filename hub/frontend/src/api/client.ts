import type {
  Agent,
  ContainerLogs,
  ContainerRef,
  ContainerSnapshot,
  ContainerStats,
  Incident,
  Organization,
  User,
} from "./types";

const API_BASE = "/api/v1";
const TOKEN_KEY = "acrwin.token";

/** Fired when the Hub rejects our session, so the app can drop back to the login screen. */
export const AUTH_EXPIRED_EVENT = "acrwin:auth-expired";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Storage blocked (private mode etc.): the session just won't survive a reload.
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken();
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      // non-JSON error body; keep statusText
    }
    if (res.status === 401 && token) {
      setToken(null);
      window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});

// ---------- Auth ----------

export async function login(username: string, password: string): Promise<User> {
  const res = await request<{ token: string; user: User }>("/auth/login", json("POST", { username, password }));
  setToken(res.token);
  return res.user;
}

export async function logout(): Promise<void> {
  try {
    await request("/auth/logout", json("POST"));
  } finally {
    setToken(null);
  }
}

export function getMe(): Promise<User> {
  return request<User>("/auth/me");
}

// ---------- Monitoring ----------

export function getAgents(): Promise<Agent[]> {
  return request<Agent[]>("/agents");
}

export function getIncidents(): Promise<Incident[]> {
  return request<Incident[]>("/incidents");
}

export function getContainers(): Promise<ContainerSnapshot[]> {
  return request<ContainerSnapshot[]>("/containers");
}

export function decideIncident(id: number, approve: boolean): Promise<Incident> {
  return request<Incident>(`/incidents/${id}/decision`, json("POST", { approve }));
}

export function getContainerLogs(
  agentId: string,
  name: string,
  after: number,
  epoch: number,
): Promise<ContainerLogs> {
  const path = `/containers/${encodeURIComponent(agentId)}/${encodeURIComponent(name)}/logs`;
  return request<ContainerLogs>(`${path}?after=${after}&epoch=${epoch}`);
}

/** Resource history for one container over the last `rangeSeconds`. */
export function getContainerStats(agentId: string, name: string, rangeSeconds: number): Promise<ContainerStats> {
  const path = `/containers/${encodeURIComponent(agentId)}/${encodeURIComponent(name)}/stats`;
  return request<ContainerStats>(`${path}?range=${rangeSeconds}`);
}

// ---------- Organisations and apps ----------

export function getOrgs(): Promise<Organization[]> {
  return request<Organization[]>("/orgs");
}

export interface NameAndDescription {
  name: string;
  description: string;
}

export function createOrg(body: NameAndDescription): Promise<Organization> {
  return request<Organization>("/orgs", json("POST", body));
}

export function updateOrg(id: number, body: NameAndDescription): Promise<Organization> {
  return request<Organization>(`/orgs/${id}`, json("PATCH", body));
}

export function deleteOrg(id: number): Promise<unknown> {
  return request(`/orgs/${id}`, json("DELETE"));
}

export function createApp(orgId: number, body: NameAndDescription): Promise<unknown> {
  return request(`/orgs/${orgId}/apps`, json("POST", body));
}

export function updateApp(appId: number, body: NameAndDescription): Promise<unknown> {
  return request(`/apps/${appId}`, json("PATCH", body));
}

export function deleteApp(appId: number): Promise<unknown> {
  return request(`/apps/${appId}`, json("DELETE"));
}

export function addContainerToApp(appId: number, ref: ContainerRef): Promise<unknown> {
  return request(`/apps/${appId}/containers`, json("POST", ref));
}

export function removeContainerFromApp(appId: number, ref: ContainerRef): Promise<unknown> {
  const path = `/apps/${appId}/containers/${encodeURIComponent(ref.agent_id)}/${encodeURIComponent(ref.container_name)}`;
  return request(path, json("DELETE"));
}

// ---------- Users ----------

export function getUsers(): Promise<User[]> {
  return request<User[]>("/users");
}

export function createUser(body: { username: string; password: string; role: string; org_ids: number[] }): Promise<User> {
  return request<User>("/users", json("POST", body));
}

export function updateUser(
  id: number,
  body: { password?: string; role?: string; org_ids?: number[] },
): Promise<User> {
  return request<User>(`/users/${id}`, json("PATCH", body));
}

export function deleteUser(id: number): Promise<unknown> {
  return request(`/users/${id}`, json("DELETE"));
}
