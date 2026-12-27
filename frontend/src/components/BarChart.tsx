import { motion } from "motion/react";

import type { ChartPoint } from "../chartData";
import { SPRING } from "../motion";
import { columnFormats, formatCell } from "../tableData";

interface ChartProps {
  name: string;
  points: ChartPoint[];
}

/** Horizontal bars, so labels of any length can be read. Each one ends in its exact value. */
export function BarChart({ points }: ChartProps) {
  const values = points.map((point) => point.value ?? 0);
  const low = Math.min(0, ...values);
  const range = Math.max(0, ...values) - low || 1;
  const zero = (-low / range) * 100;
  const format = columnFormats(
    points.map((point) => [point.value]),
    1,
  )[0];

  return (
    <ul className="bars">
      {points.map(({ label, value }, index) => (
        <li key={index} className="bar-row">
          <span className="bar-label" title={label}>
            {label}
          </span>
          <span className="bar-track">
            {value !== null && (
              <motion.span
                className="bar"
                data-negative={value < 0 || undefined}
                style={{
                  left: `${value < 0 ? zero - (-value / range) * 100 : zero}%`,
                  width: `${(Math.abs(value) / range) * 100}%`,
                }}
                initial={{ scaleX: 0 }}
                animate={{ scaleX: 1 }}
                transition={{ ...SPRING, bounce: 0, delay: index * 0.03 }}
              />
            )}
            {low < 0 && <span className="bar-zero" style={{ left: `${zero}%` }} />}
          </span>
          <span className="bar-value">{value === null ? "—" : formatCell(value, format)}</span>
        </li>
      ))}
    </ul>
  );
}
