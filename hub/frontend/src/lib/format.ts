export type Unit = "percent" | "mb" | "bps";

const BYTE_UNITS = ["B", "KB", "MB", "GB", "TB"];

/** Pick a display unit for an axis whose top value is `max`. */
export function axisUnit(unit: Unit, max: number): { div: number; suffix: string } {
  if (unit === "percent") return { div: 1, suffix: "%" };
  // Memory arrives in MB; rates arrive in bytes/second.
  const base = unit === "mb" ? 2 : 0;
  const raw = unit === "mb" ? max * 1024 * 1024 : max;
  let i = 0;
  while (i < BYTE_UNITS.length - 1 && raw >= 1024 ** (i + 1)) i++;
  const div = 1024 ** (i - base);
  return { div, suffix: BYTE_UNITS[i] + (unit === "bps" ? "/s" : "") };
}

export function formatValue(unit: Unit, v: number | null | undefined): string {
  if (v == null) return "—";
  const { div, suffix } = axisUnit(unit, Math.abs(v));
  const n = v / div;
  const digits = n === 0 ? 0 : n < 10 ? 2 : n < 100 ? 1 : 0;
  return `${n.toFixed(digits)}${unit === "percent" ? "" : " "}${suffix}`;
}
