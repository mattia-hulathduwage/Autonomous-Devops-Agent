import type { CSSProperties } from "react";
import type { Agent } from "../api/types";

export function AgentBar({ agents }: { agents: Agent[] }) {
  if (agents.length === 0) {
    return <span style={{ color: "var(--muted)", fontSize: 13 }}>no agents registered yet</span>;
  }

  return (
    <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
      {agents.map((a) => (
        <div
          key={a.agent_id}
          style={{
            display: "flex",
            alignItems: "center",
            gap: 8,
            background: "var(--raised)",
            borderRadius: 999,
            padding: "6px 14px",
            fontSize: 13,
          }}
        >
          <span
            className={`status-dot${a.online ? " pulse" : ""}`}
            style={{ "--dot": a.online ? "var(--ok)" : "var(--off)" } as CSSProperties}
            title={a.online ? "Online" : "Offline"}
          />
          {a.agent_id}
        </div>
      ))}
    </div>
  );
}
