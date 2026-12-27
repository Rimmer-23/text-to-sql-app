import type { CellValue, QueryResponse } from "./types";

/** One number per label. `null` is a gap: there is no value, which is not the same as zero. */
export interface ChartPoint {
  label: string;
  value: number | null;
  /** Position on a time axis, in ms. Only set for `line` charts. */
  time?: number;
}

export interface ChartData {
  /** Lines are for change over time; everything else is compared with bars. */
  kind: "bars" | "line";
  labelColumn: string;
  /** Columns that can be plotted. They are shown one at a time: units may differ. */
  measures: { name: string; points: ChartPoint[] }[];
  /** Rows left out of a bar chart that would be too long to read. */
  hiddenRows: number;
}

export const MAX_BARS = 20;
const MIN_LINE_POINTS = 3;

// "id", "customer_id", "Customer ID": numbers that name things, so their size means nothing.
const ID_COLUMN = /(^|[_\s])(id|zip|code)$/i;
const PERIOD_COLUMN = /(^|[_\s])(year|quarter|month|week|day|hour|weekday)$/i;

/**
 * Decides how a result can be drawn, or that it can't: it takes at least two rows, a column that
 * names each row, and a column of numbers.
 */
export function chartFor({ columns, rows }: QueryResponse): ChartData | null {
  if (rows.length < 2) return null;
  const column = (index: number) => rows.map((row) => row[index] ?? null);
  const indexes = columns.map((_, index) => index);

  const isNumeric = (index: number) => {
    const filled = column(index).filter((value) => value !== null);
    return filled.length > 0 && filled.every((value) => typeof value === "number");
  };
  const numeric = indexes.filter(isNumeric);
  const canLabel = (index: number) => {
    const values = column(index);
    return values.every((value) => value !== null) && new Set(values).size === rows.length;
  };

  // A name or a date first; else a number that stands for a period (2025) or an entity (an ID).
  const labelIndex =
    indexes.find((index) => !numeric.includes(index) && canLabel(index)) ??
    numeric.find((index) => PERIOD_COLUMN.test(columns[index]!) && canLabel(index)) ??
    numeric.find((index) => ID_COLUMN.test(columns[index]!) && canLabel(index));
  if (labelIndex === undefined) return null;

  const measureIndexes = numeric.filter(
    (index) =>
      index !== labelIndex &&
      !ID_COLUMN.test(columns[index]!) &&
      !PERIOD_COLUMN.test(columns[index]!),
  );
  if (measureIndexes.length === 0) return null;

  const labels = column(labelIndex).map(String);
  const times = column(labelIndex).map((value) => toTime(value, columns[labelIndex]!));
  const isTimeline = rows.length >= MIN_LINE_POINTS && times.every((time) => time !== null);

  const measures = measureIndexes.map((index) => {
    const values = column(index) as (number | null)[];
    const points: ChartPoint[] = values.map((value, row) =>
      isTimeline
        ? { label: labels[row]!, value, time: times[row]! }
        : { label: labels[row]!, value },
    );
    return {
      name: columns[index]!,
      points: isTimeline
        ? points.sort((a, b) => a.time! - b.time!) // the query may order by value
        : points.slice(0, MAX_BARS),
    };
  });

  return {
    kind: isTimeline ? "line" : "bars",
    labelColumn: columns[labelIndex]!,
    measures,
    hiddenRows: isTimeline ? 0 : Math.max(0, rows.length - MAX_BARS),
  };
}

const TIME =
  /^(\d{4})(?:-(?:Q([1-4])|(\d{2})(?:-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?)?))?$/;

/** 2025, 2025-Q3, 2025-07, 2025-07-31 or 2025-07-31 10:30:00 as UTC milliseconds. */
function toTime(value: CellValue, column: string): number | null {
  // A bare number is only a year in a column that says so; 2025 could also be a price.
  if (typeof value === "number" && !/(^|[_\s])year$/i.test(column)) return null;
  const match = TIME.exec(String(value));
  if (!match) return null;
  const [year, quarter, month, day, hour, minute, second] = match.slice(1).map(Number);
  const monthIndex = quarter ? (quarter - 1) * 3 : (month || 1) - 1;
  const time = Date.UTC(year!, monthIndex, day || 1, hour || 0, minute || 0, second || 0);
  return monthIndex < 12 ? time : null;
}

/** Round numbers around the data, always including zero so sizes can be compared. */
export function axisTicks(values: number[], count = 4): number[] {
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  if (low === high) return [0, 1];
  const rough = (high - low) / count;
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].find((factor) => factor * magnitude >= rough)! * magnitude;
  const first = Math.floor(low / step + 1e-9);
  const last = Math.ceil(high / step - 1e-9);
  return Array.from({ length: last - first + 1 }, (_, index) =>
    Number(((first + index) * step).toPrecision(12)),
  );
}

/** For an axis: 0, 2,500, 20K. For exact values use `formatCell`. */
export function formatTick(value: number): string {
  return Math.abs(value) >= 10_000
    ? value.toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 1 })
    : value.toLocaleString("en-US", { maximumFractionDigits: 6 });
}
