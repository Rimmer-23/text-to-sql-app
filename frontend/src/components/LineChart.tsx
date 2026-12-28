import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";

import { axisTicks, formatTick } from "../chartData";
import type { ChartPoint } from "../chartData";
import { columnFormats, formatCell } from "../tableData";

const HEIGHT = 240;
const MARGIN = { top: 12, right: 16, bottom: 28 };
const CHAR_WIDTH = 7.3; // Spline Sans Mono at 12px, enough to reserve room for axis labels
const DEFAULT_WIDTH = 600; // until the first measurement

interface LineChartProps {
  name: string;
  points: ChartPoint[];
}

/** Change over time, to scale: missing periods leave room. Point or use arrow keys for values. */
export function LineChart({ name, points }: LineChartProps) {
  const container = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(DEFAULT_WIDTH);
  const [active, setActive] = useState<number | null>(null);

  useEffect(() => {
    if (!container.current || !window.ResizeObserver) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width));
    observer.observe(container.current);
    return () => observer.disconnect();
  }, []);

  const values = points.flatMap(({ value }) => (value === null ? [] : [value]));
  const format = columnFormats(
    values.map((value) => [value]),
    1,
  )[0];
  const ticks = axisTicks(values);
  const low = ticks[0]!;
  const high = ticks.at(-1)!;
  const start = points[0]!.time!;
  const end = points.at(-1)!.time!;

  const left = Math.max(...ticks.map((tick) => formatTick(tick).length)) * CHAR_WIDTH + 12;
  const plotWidth = Math.max(width - left - MARGIN.right, 1);
  const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const x = (time: number) => left + ((time - start) / (end - start || 1)) * plotWidth;
  const y = (value: number) => MARGIN.top + ((high - value) / (high - low)) * plotHeight;

  const xOf = (index: number) => x(points[index]!.time!);
  const activePoint = active === null ? null : points[active]!;

  function handlePointer(event: PointerEvent<SVGSVGElement>) {
    const pointer = event.clientX - event.currentTarget.getBoundingClientRect().left;
    let nearest = 0;
    points.forEach((_, index) => {
      if (Math.abs(xOf(index) - pointer) < Math.abs(xOf(nearest) - pointer)) nearest = index;
    });
    setActive(nearest);
  }

  function handleKey(event: KeyboardEvent) {
    const last = points.length - 1;
    const next = {
      ArrowLeft: Math.max((active ?? last + 1) - 1, 0),
      ArrowRight: Math.min((active ?? -1) + 1, last),
      Home: 0,
      End: last,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    setActive(next);
  }

  return (
    <div ref={container} className="line-chart">
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={`Line chart of ${name}, ${points[0]!.label} to ${points.at(-1)!.label}`}
        tabIndex={0}
        onPointerMove={handlePointer}
        onPointerDown={handlePointer}
        onPointerLeave={() => setActive(null)}
        onKeyDown={handleKey}
        onBlur={() => setActive(null)}
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              className={tick === 0 ? "chart-baseline" : "chart-grid"}
              x1={left}
              x2={width - MARGIN.right}
              y1={y(tick)}
              y2={y(tick)}
            />
            <text className="chart-tick" x={left - 10} y={y(tick)} dy="0.32em" textAnchor="end">
              {formatTick(tick)}
            </text>
          </g>
        ))}
        {visibleLabels(points, xOf, plotWidth).map(({ index, anchor }) => (
          <text
            key={index}
            className="chart-tick"
            x={xOf(index)}
            y={HEIGHT - 6}
            textAnchor={anchor}
          >
            {points[index]!.label}
          </text>
        ))}

        <motion.path
          className="chart-line"
          d={linePath(points, x, y)}
          initial={{ pathLength: 0 }}
          animate={{ pathLength: 1 }}
          transition={{ duration: 0.9, ease: [0.65, 0, 0.35, 1] }}
        />
        {/* A value between two gaps has no line to be seen on. */}
        {points.map(({ value, time }, index) =>
          value !== null &&
          (points[index - 1]?.value ?? null) === null &&
          (points[index + 1]?.value ?? null) === null ? (
            <circle key={index} className="chart-dot" cx={x(time!)} cy={y(value)} r={4} />
          ) : null,
        )}

        {activePoint && (
          <>
            <line
              className="chart-crosshair"
              x1={x(activePoint.time!)}
              x2={x(activePoint.time!)}
              y1={MARGIN.top}
              y2={HEIGHT - MARGIN.bottom}
            />
            {activePoint.value !== null && (
              <circle
                className="chart-dot"
                cx={x(activePoint.time!)}
                cy={y(activePoint.value)}
                r={5}
              />
            )}
          </>
        )}
      </svg>

      <div
        className="chart-tooltip"
        role="status"
        data-visible={activePoint !== null || undefined}
        // Kept inside the chart: near an edge it opens towards the middle.
        style={
          activePoint
            ? {
                left: x(activePoint.time!),
                translate: `${(-(x(activePoint.time!) - left) / plotWidth) * 100}% 0`,
              }
            : undefined
        }
      >
        {activePoint && (
          <>
            <strong>
              {activePoint.value === null ? "No value" : formatCell(activePoint.value, format)}
            </strong>
            <span>{activePoint.label}</span>
          </>
        )}
      </div>
    </div>
  );
}

function linePath(
  points: ChartPoint[],
  x: (time: number) => number,
  y: (value: number) => number,
): string {
  let path = "";
  let drawing = false;
  for (const { value, time } of points) {
    if (value === null) {
      drawing = false;
    } else {
      path += `${drawing ? "L" : "M"}${x(time!).toFixed(1)} ${y(value).toFixed(1)}`;
      drawing = true;
    }
  }
  return path;
}

/** The first and last label, and as many between them as fit without touching. */
function visibleLabels(points: ChartPoint[], xOf: (index: number) => number, plotWidth: number) {
  const last = points.length - 1;
  const half = (Math.max(...points.map(({ label }) => label.length)) * CHAR_WIDTH) / 2;
  const gap = 20;
  const first = { index: 0, anchor: "start" as const };
  if (plotWidth < 4 * half + gap) return [first];

  const between = [];
  let taken = xOf(0) + 2 * half;
  for (let index = 1; index < last; index++) {
    const center = xOf(index);
    if (center - half < taken + gap || center + half > xOf(last) - 2 * half - gap) continue;
    between.push({ index, anchor: "middle" as const });
    taken = center + half;
  }
  return [first, ...between, { index: last, anchor: "end" as const }];
}
