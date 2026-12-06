// Mirrors hub/app/schemas.py — keep in sync with the backend contract.

export type DiagnosisTier = "tier1" | "tier2" | "unmatched";

export type IncidentStatus =
  | "detected"
  | "authorized"
  | "pending_approval"
  | "dispatched"
  | "rejected"
  | "succeeded"
  | "failed";

export interface Agent {
  agent_id: string;
  hostname: string;
  last_heartbeat: string;
  online: boolean;
}

export interface ContainerSnapshot {
  agent_id: string;
  name: string;
  container_id: string;
  image: string;
  status: string;
  cpu_percent: number | null;
  memory_percent: number | null;
  memory_usage_mb: number | null;
  started_at: string | null;
  /** null = the container has no health check (or an older agent reported it). */
  health?: "healthy" | "unhealthy" | "starting" | null;
  updated_at: string;
}

/** One point in a container's resource history: the average over a time bucket
 *  starting at `t`. Rates are bytes per second; null = no reading. */
export interface StatsPoint {
  t: string;
  cpu_percent: number | null;
  memory_usage_mb: number | null;
  memory_percent: number | null;
  net_rx_bps: number | null;
  net_tx_bps: number | null;
  block_read_bps: number | null;
  block_write_bps: number | null;
}

/** A restart the system carried out on this container (from an incident). */
export interface RestartEvent {
  t: string;
  incident_id: number;
  succeeded: boolean;
  /** The incident's signal, e.g. "resource:memory_high (96.9%)". */
  reason: string;
}

export interface ContainerStats {
  /** Hub time the window ends at. */
  now: string;
  /** Width of each point's time bucket. */
  step_seconds: number;
  points: StatsPoint[];
  restarts: RestartEvent[];
}

export interface Incident {
  id: number;
  agent_id: string;
  container_name: string;
  detected_at: string;
  resolved_at: string | null;
  signal: string;
  log_snippet: string;
  cpu_percent: number | null;
  memory_percent: number | null;
  diagnosis_tier: DiagnosisTier | string;
  reasoning: string;
  action: string;
  /** Shell command for a non-whitelisted action; runs only after approval. */
  command: string;
  /** AI-written summary of the fix. Informational; may not match the command. */
  fix_description: string;
  status: IncidentStatus | string;
  outcome_detail: string;
}

export interface LogLine {
  seq: number;
  text: string;
}

export interface ContainerLogs {
  /** 0 until the agent has attached; changes whenever the Hub's buffer is reset. */
  epoch: number;
  lines: LogLine[];
  last_seq: number;
}

export type Role = "super" | "user";

export interface User {
  id: number;
  username: string;
  role: Role;
  org_ids: number[];
}

export interface ContainerRef {
  agent_id: string;
  container_name: string;
}

export interface OrgApp {
  id: number;
  name: string;
  description: string;
  containers: ContainerRef[];
}

export interface Organization {
  id: number;
  name: string;
  description: string;
  apps: OrgApp[];
}
