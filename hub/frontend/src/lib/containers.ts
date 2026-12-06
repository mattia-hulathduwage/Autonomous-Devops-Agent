import type { ContainerSnapshot } from "../api/types";

export function logsPageUrl(agentId: string, name: string): string {
  return `/logs/${encodeURIComponent(agentId)}/${encodeURIComponent(name)}`;
}

/** Stable map/set key for a container, which is identified by (agent_id, name). */
export function containerKey(agentId: string, name: string): string {
  return `${agentId}\u0000${name}`;
}

export type ContainerState = "ok" | "starting" | "unhealthy" | "down" | "unknown";

/** Overall state: whether it's running, and if so what its health check says. */
export function containerState(snap: ContainerSnapshot | undefined): ContainerState {
  if (!snap) return "unknown";
  if (snap.status !== "running") return "down";
  if (snap.health === "unhealthy") return "unhealthy";
  if (snap.health === "starting") return "starting";
  return "ok";
}

export const STATE_COLOR: Record<ContainerState, string> = {
  ok: "var(--ok)",
  starting: "var(--warn)",
  unhealthy: "var(--crit)",
  down: "var(--crit)",
  unknown: "var(--off)",
};

export function statusLabel(snap: ContainerSnapshot): string {
  return snap.status === "running" && snap.health ? `${snap.status} (${snap.health})` : snap.status;
}
