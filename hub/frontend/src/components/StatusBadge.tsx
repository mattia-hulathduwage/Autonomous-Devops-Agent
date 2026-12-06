import type { IncidentStatus } from "../api/types";

const STATUS_COLORS: Record<string, { bg: string; fg: string }> = {
  detected: { bg: "var(--badge-indigo-bg)", fg: "var(--badge-indigo-fg)" },
  authorized: { bg: "var(--badge-blue-bg)", fg: "var(--badge-blue-fg)" },
  dispatched: { bg: "var(--badge-blue-bg)", fg: "var(--badge-blue-fg)" },
  pending_approval: { bg: "var(--badge-amber-bg)", fg: "var(--badge-amber-fg)" },
  succeeded: { bg: "var(--badge-green-bg)", fg: "var(--badge-green-fg)" },
  rejected: { bg: "var(--badge-red-bg)", fg: "var(--badge-red-fg)" },
  failed: { bg: "var(--badge-red-bg)", fg: "var(--badge-red-fg)" },
};

export function StatusBadge({ status }: { status: IncidentStatus | string }) {
  const colors = STATUS_COLORS[status] ?? { bg: "var(--badge-grey-bg)", fg: "var(--badge-grey-fg)" };
  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 9px",
        borderRadius: 999,
        fontSize: 11,
        fontWeight: 600,
        background: colors.bg,
        color: colors.fg,
        whiteSpace: "nowrap",
      }}
    >
      {status.replace(/_/g, " ")}
    </span>
  );
}
