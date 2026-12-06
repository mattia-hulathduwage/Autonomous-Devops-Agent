import { describeAction } from "../api/whitelist";

export function ActionLabel({ action }: { action: string }) {
  if (!action) {
    return <span style={{ color: "var(--muted)", fontSize: 12 }}>none proposed</span>;
  }
  return <span title={action}>{describeAction(action)}</span>;
}
