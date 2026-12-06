import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { axisUnit, formatValue, type Unit } from "../lib/format";

export interface Series {
  key: string;
  label: string;
  /** CSS colour, normally var(--series-N). */
  color: string;
  values: (number | null)[];
}

/** A moment to mark on the chart, e.g. a restart. */
export interface Marker {
  t: number;
  label: string;
  /** Failed actions are drawn in the critical colour. */
  failed?: boolean;
}

const HEIGHT = 178;
const PAD = { top: 18, right: 12, bottom: 24, left: 62 };
const MARKER_HIT_PX = 10; // hovering this close to a marker lists it in the tooltip
const DAY = 86_400e3;
// Tick spacings to choose from, smallest first.
const TICK_STEPS = [30e3, 60e3, 120e3, 300e3, 600e3, 900e3, 1800e3, 3600e3, 2 * 3600e3, 3 * 3600e3, 6 * 3600e3, 12 * 3600e3, DAY, 2 * DAY];

function niceStep(rough: number): number {
  const pow = 10 ** Math.floor(Math.log10(rough));
  const f = rough / pow;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * pow;
}

function timeLabel(ms: number, withSeconds = false): string {
  return new Date(ms).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    ...(withSeconds ? { second: "2-digit" } : {}),
  });
}

function dateLabel(ms: number): string {
  return new Date(ms).toLocaleDateString([], { month: "short", day: "numeric" });
}

// ---------- Chart ----------

interface Props {
  title: string;
  unit: Unit;
  times: number[];
  series: Series[];
  /** [start, end] of the x axis in ms. */
  domain: [number, number];
  /** Smallest top for the y axis, so a near-idle container doesn't look busy. */
  minMax?: number;
  /** Points further apart than this are not joined by a line (a gap in the data). */
  gapMs?: number;
  markers?: Marker[];
}

/** Time-series line chart with a hover crosshair. One y axis, shared by every series. */
export function LineChart({ title, unit, times, series, domain, minMax = 0, gapMs = 60e3, markers = [] }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(480);
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.max(240, entry.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const hasData = series.some((s) => s.values.some((v) => v != null));
  const dataMax = Math.max(0, ...series.flatMap((s) => s.values.filter((v): v is number => v != null)));

  // Y scale in display units so ticks land on round numbers (e.g. 0, 250, 500 KB/s).
  const { div, suffix } = axisUnit(unit, Math.max(dataMax, minMax));
  const step = niceStep(Math.max(dataMax, minMax, unit === "percent" ? 1 : 1e-9) / div / 4);
  const top = Math.max(step, Math.ceil(dataMax / div / step) * step, Math.ceil(minMax / div / step) * step);
  const yTicks: number[] = [];
  for (let v = 0; v <= top + step / 2; v += step) yTicks.push(v);

  const innerW = width - PAD.left - PAD.right;
  const innerH = HEIGHT - PAD.top - PAD.bottom;
  const [t0, t1] = domain;
  const x = (t: number) => PAD.left + ((t - t0) / Math.max(1, t1 - t0)) * innerW;
  const y = (v: number) => PAD.top + innerH - (v / div / top) * innerH;

  // Each series is split into runs of consecutive readings; gaps (no reading, or a
  // long silence) break the line instead of drawing a misleading slope across them.
  const runs = series.map((s) => {
    const out: [number, number][][] = [];
    let run: [number, number][] = [];
    s.values.forEach((v, i) => {
      if (v == null || (i > 0 && times[i] - times[i - 1] > gapMs)) {
        if (run.length) out.push(run);
        run = [];
      }
      if (v != null) run.push([x(times[i]), y(v)]);
    });
    if (run.length) out.push(run);
    return out;
  });
  const pt = ([px, py]: [number, number]) => `${px.toFixed(1)},${py.toFixed(1)}`;
  const linePath = (r: [number, number][][]) => r.map((run) => "M" + run.map(pt).join("L")).join("");
  const areaPath = (r: [number, number][][]) =>
    r
      .map((run) => `M${pt([run[0][0], y(0)])}L${run.map(pt).join("L")}L${pt([run[run.length - 1][0], y(0)])}Z`)
      .join("");

  // Time ticks: about one every 120px, on round local times (whole minutes, hours, midnights).
  const span = t1 - t0;
  const tickEvery = TICK_STEPS.find((ms) => span / ms <= innerW / 120) ?? TICK_STEPS[TICK_STEPS.length - 1];
  const tz = new Date(t0).getTimezoneOffset() * 60e3;
  const xTicks: number[] = [];
  for (let t = Math.ceil((t0 - tz) / tickEvery) * tickEvery + tz; t <= t1; t += tickEvery) xTicks.push(t);
  const multiDay = span > DAY;
  const tickLabel = (t: number) =>
    tickEvery >= DAY ? dateLabel(t) : multiDay ? `${dateLabel(t)} ${timeLabel(t)}` : timeLabel(t);

  const nearest = (clientX: number) => {
    const rect = wrapRef.current!.getBoundingClientRect();
    const t = t0 + ((clientX - rect.left - PAD.left) / innerW) * span;
    let best = -1;
    let bestDist = Infinity;
    times.forEach((ti, i) => {
      const d = Math.abs(ti - t);
      if (d < bestDist) {
        bestDist = d;
        best = i;
      }
    });
    return best < 0 ? null : best;
  };

  const onMove = (e: PointerEvent) => setHover(nearest(e.clientX));
  const onKey = (e: KeyboardEvent) => {
    if (!times.length) return;
    if (e.key === "ArrowLeft") setHover((h) => Math.max(0, (h ?? times.length) - 1));
    else if (e.key === "ArrowRight") setHover((h) => Math.min(times.length - 1, (h ?? -1) + 1));
    else if (e.key === "Escape") setHover(null);
    else return;
    e.preventDefault();
  };

  const hx = hover != null ? x(times[hover]) : 0;
  const tooltipLeft = hx > width / 2;
  const shownMarkers = markers.filter((m) => m.t >= t0 && m.t <= t1);
  const nearMarkers = hover != null ? shownMarkers.filter((m) => Math.abs(x(m.t) - hx) <= MARKER_HIT_PX) : [];

  return (
    <div className="chart" ref={wrapRef}>
      {!hasData ? (
        <div className="chart-empty" style={{ height: HEIGHT }}>
          No readings yet
        </div>
      ) : (
        <>
          <svg
            width={width}
            height={HEIGHT}
            role="img"
            aria-label={`${title} over time`}
            tabIndex={0}
            onPointerMove={onMove}
            onPointerLeave={() => setHover(null)}
            onKeyDown={onKey}
            onBlur={() => setHover(null)}
          >
            {yTicks.map((v) => (
              <g key={v}>
                <line className="chart-gridline" x1={PAD.left} x2={width - PAD.right} y1={y(v * div)} y2={y(v * div)} />
                <text className="chart-axis" x={PAD.left - 8} y={y(v * div)} dy="0.32em" textAnchor="end">
                  {+v.toFixed(2)}
                  {unit === "percent" ? "%" : ` ${suffix}`}
                </text>
              </g>
            ))}
            {xTicks.map((t) => (
              <text key={t} className="chart-axis" x={x(t)} y={HEIGHT - 6} textAnchor="middle">
                {tickLabel(t)}
              </text>
            ))}
            {series.length === 1 && (
              <path className="chart-area" d={areaPath(runs[0])} style={{ fill: series[0].color }} />
            )}
            {series.map((s, i) => (
              <path key={s.key} className="chart-line" d={linePath(runs[i])} style={{ stroke: s.color }} />
            ))}
            {shownMarkers.map((m) => (
              <g key={m.t} className={`chart-marker${m.failed ? " failed" : ""}`}>
                <title>{`${m.label} · ${timeLabel(m.t, true)}`}</title>
                <line x1={x(m.t)} x2={x(m.t)} y1={PAD.top} y2={PAD.top + innerH} />
                <circle cx={x(m.t)} cy={PAD.top - 8} r={7} />
                <RestartGlyph cx={x(m.t)} cy={PAD.top - 8} />
              </g>
            ))}
            {hover != null && (
              <g>
                <line className="chart-crosshair" x1={hx} x2={hx} y1={PAD.top} y2={PAD.top + innerH} />
                {series.map((s) =>
                  s.values[hover] != null ? (
                    <circle
                      key={s.key}
                      className="chart-dot"
                      cx={hx}
                      cy={y(s.values[hover]!)}
                      r={4.5}
                      style={{ fill: s.color }}
                    />
                  ) : null,
                )}
              </g>
            )}
          </svg>
          {hover != null && (
            <div
              className="chart-tooltip"
              style={tooltipLeft ? { right: width - hx + 10 } : { left: hx + 10 }}
              role="status"
            >
              <div className="chart-tooltip-time">
                {multiDay ? `${dateLabel(times[hover])} ${timeLabel(times[hover])}` : timeLabel(times[hover], true)}
              </div>
              {series.map((s) => (
                <div key={s.key} className="chart-tooltip-row">
                  <span className="line-key" style={{ background: s.color }} />
                  <strong>{formatValue(unit, s.values[hover])}</strong>
                  <span>{s.label}</span>
                </div>
              ))}
              {nearMarkers.map((m) => (
                <div key={m.t} className={`chart-tooltip-row chart-tooltip-marker${m.failed ? " failed" : ""}`}>
                  <span>↻</span>
                  <strong>{m.label}</strong>
                  <span>{timeLabel(m.t, true)}</span>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

/** Small circular-arrow icon drawn inside a marker badge. */
export function RestartGlyph({ cx, cy }: { cx: number; cy: number }) {
  return (
    <g transform={`translate(${cx - 4},${cy - 4})`} className="chart-marker-glyph">
      <path d="M7 4a3 3 0 1 1-1-2.2" />
      <path d="M6.6 0.2 6.2 2.1 4.3 1.8" />
    </g>
  );
}
