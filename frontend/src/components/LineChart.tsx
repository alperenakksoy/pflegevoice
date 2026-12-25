import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { formatDate, formatNumber } from "../lib/format";
import { useText } from "../lib/i18n";
import type { TrendPoint } from "../lib/types";

export interface Series {
  name: string;
  points: TrendPoint[];
}

const HEIGHT = 150;
const PAD = { top: 14, right: 46, bottom: 24, left: 38 };

/** Round axis steps that cover the data with some air. */
function ticksFor(low: number, high: number): number[] {
  const span = Math.max(high - low, 1);
  const step = [0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200, 500].find((s) => span / s <= 3) ?? 1000;
  const first = Math.floor(low / step) * step;
  const ticks = [first];
  while ((ticks.at(-1) ?? 0) < high) ticks.push((ticks.at(-1) ?? 0) + step);
  return ticks;
}

export function LineChart({ title, unit, series }: { title: string; unit: string | null; series: Series[] }) {
  const { language } = useText();
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(320);
  const [active, setActive] = useState<number | null>(null);

  useEffect(() => {
    if (!box.current) return;
    const observer = new ResizeObserver(([entry]) => entry && setWidth(entry.contentRect.width));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const all = series.flatMap((s) => s.points);
  const times = [...new Set(all.map((p) => Date.parse(p.at)))].sort((a, b) => a - b);
  const [first, last] = [times[0] ?? 0, times.at(-1) ?? 1];
  const ticks = ticksFor(Math.min(...all.map((p) => p.value)), Math.max(...all.map((p) => p.value)));
  const [low, high] = [ticks[0] ?? 0, ticks.at(-1) ?? 1];
  const x = (time: number) => PAD.left + (last === first ? 0.5 : (time - first) / (last - first)) * (width - PAD.left - PAD.right);
  const y = (value: number) => PAD.top + (1 - (value - low) / (high - low)) * (HEIGHT - PAD.top - PAD.bottom);
  const day = (time: number) => formatDate(new Date(time).toISOString(), language, { day: "numeric", month: "short" });
  const shown = active === null ? null : (times[active] ?? null);

  const point = (event: PointerEvent<SVGSVGElement>) => {
    const position = event.clientX - event.currentTarget.getBoundingClientRect().left;
    let nearest = 0;
    times.forEach((time, i) => {
      if (Math.abs(x(time) - position) < Math.abs(x(times[nearest] ?? 0) - position)) nearest = i;
    });
    setActive(nearest);
  };
  const step = (event: KeyboardEvent) => {
    const move = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!move) return;
    event.preventDefault();
    setActive((i) => Math.min(times.length - 1, Math.max(0, (i ?? times.length - 1) + move)));
  };

  return (
    <figure className="chart">
      <figcaption>
        <span className="chart-title">{title}</span>
        {unit && <span className="muted"> {unit}</span>}
        {series.length > 1 && (
          <span className="legend">
            {series.map((s, i) => <span key={s.name}><i className={`key s${i + 1}`} />{s.name}</span>)}
          </span>
        )}
      </figcaption>
      <div className="plot" ref={box} dir="ltr">
        <svg width={width} height={HEIGHT} role="img" tabIndex={0}
          aria-label={`${title}: ${series.map((s) => `${series.length > 1 ? s.name : ""} ${formatNumber(s.points.at(-1)?.value ?? 0)}`).join(", ")} ${unit ?? ""}`}
          onPointerMove={point} onPointerDown={point} onPointerLeave={() => setActive(null)}
          onKeyDown={step} onFocus={() => setActive(times.length - 1)} onBlur={() => setActive(null)}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line className="grid" x1={PAD.left} x2={width - PAD.right} y1={y(tick)} y2={y(tick)} />
              <text className="tick" x={PAD.left - 8} y={y(tick) + 4} textAnchor="end">{formatNumber(tick, 1)}</text>
            </g>
          ))}
          {times.length > 0 && <text className="tick" x={PAD.left} y={HEIGHT - 6}>{day(first)}</text>}
          {last !== first && <text className="tick" x={width - PAD.right} y={HEIGHT - 6} textAnchor="end">{day(last)}</text>}
          {shown !== null && <line className="crosshair" x1={x(shown)} x2={x(shown)} y1={PAD.top} y2={HEIGHT - PAD.bottom} />}
          {series.map((s, i) => {
            const end = s.points.at(-1);
            const hovered = shown === null ? undefined : s.points.find((p) => Date.parse(p.at) === shown);
            return (
              <g key={s.name}>
                <polyline className={`line s${i + 1}`} points={s.points.map((p) => `${x(Date.parse(p.at))},${y(p.value)}`).join(" ")} />
                {end && <circle className={`dot s${i + 1}`} cx={x(Date.parse(end.at))} cy={y(end.value)} r="4.5" />}
                {hovered && hovered !== end && <circle className={`dot s${i + 1}`} cx={x(shown ?? 0)} cy={y(hovered.value)} r="4.5" />}
                {end && <text className="end-label" x={x(Date.parse(end.at)) + 10} y={y(end.value) + 4}>{formatNumber(end.value)}</text>}
              </g>
            );
          })}
        </svg>
        {shown !== null && (
          <div className="tooltip" style={x(shown) > width / 2 ? { right: width - x(shown) + 12 } : { left: x(shown) + 12 }}>
            {series.map((s, i) => {
              const p = s.points.find((q) => Date.parse(q.at) === shown);
              return p && (
                <p key={s.name}>
                  {series.length > 1 && <i className={`key s${i + 1}`} />}
                  <strong>{formatNumber(p.value)}</strong> {series.length > 1 ? s.name : unit}
                </p>
              );
            })}
            <p className="muted">{formatDate(new Date(shown).toISOString(), language, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false })}</p>
          </div>
        )}
      </div>
    </figure>
  );
}
