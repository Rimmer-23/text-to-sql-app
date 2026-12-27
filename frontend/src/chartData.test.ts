import { describe, expect, it } from "vitest";

import { axisTicks, chartFor, formatTick } from "./chartData";
import type { CellValue } from "./types";

const chart = (columns: string[], rows: CellValue[][]) =>
  chartFor({ sql: "", columns, rows, row_count: rows.length, truncated: false });

describe("chartFor", () => {
  it("compares categories with bars, in the order of the answer", () => {
    const data = chart(
      ["category", "revenue"],
      [
        ["Machines", 300],
        ["Beans", null],
        ["Grinders", 100],
      ],
    )!;
    expect(data.kind).toBe("bars");
    expect(data.measures).toEqual([
      {
        name: "revenue",
        points: [
          { label: "Machines", value: 300 },
          { label: "Beans", value: null },
          { label: "Grinders", value: 100 },
        ],
      },
    ]);
  });

  it.each([
    [["2025-02", "2025-01", "2025-03"]],
    [["2025-Q2", "2025-Q1", "2025-Q3"]],
    [["2025-01-02", "2025-01-01", "2025-02-01"]],
    [["2025-01-01 10:30:00", "2025-01-01 09:00:00", "2025-01-02 00:00:00"]],
  ])("draws %j as a line in time order", ([second, first, third]) => {
    const data = chart(
      ["period", "n"],
      [
        [second!, 2],
        [first!, 1],
        [third!, 3],
      ],
    )!;
    expect(data.kind).toBe("line");
    expect(data.measures[0]!.points.map((point) => point.value)).toEqual([1, 2, 3]);
  });

  it("reads a numeric year as a period, not as a value", () => {
    const data = chart(
      ["year", "n"],
      [
        [2023, 5],
        [2024, 6],
        [2025, 7],
      ],
    )!;
    expect([data.kind, data.labelColumn, data.measures.length]).toEqual(["line", "year", 1]);
  });

  it("offers every measure but never plots IDs", () => {
    const data = chart(
      ["customer_id", "name", "orders", "revenue"],
      [
        [1, "Ann", 2, 10],
        [2, "Bob", 3, 20],
      ],
    )!;
    expect(data.labelColumn).toBe("name");
    expect(data.measures.map((measure) => measure.name)).toEqual(["orders", "revenue"]);
  });

  it.each<[string, string[], CellValue[][]]>([
    ["a single row", ["a", "n"], [["x", 1]]],
    [
      "no numbers",
      ["a", "b"],
      [
        ["x", "y"],
        ["z", "w"],
      ],
    ],
    [
      "labels that repeat",
      ["city", "n"],
      [
        ["x", 1],
        ["x", 2],
      ],
    ],
    [
      "only an ID to plot",
      ["name", "customer_id"],
      [
        ["x", 1],
        ["y", 2],
      ],
    ],
    [
      "nothing to name the rows",
      ["a", "b"],
      [
        [1, 2],
        [3, 4],
      ],
    ],
  ])("has no chart for %s", (_, columns, rows) => {
    expect(chart(columns, rows)).toBeNull();
  });

  it("limits the number of bars and says how many are missing", () => {
    const rows = Array.from({ length: 25 }, (_, index) => [`item ${index}`, index]);
    const data = chart(["item", "n"], rows)!;
    expect(data.measures[0]!.points).toHaveLength(20);
    expect(data.hiddenRows).toBe(5);
  });
});

describe("axis", () => {
  it("uses round steps and includes zero", () => {
    expect(axisTicks([730, 2100])).toEqual([0, 1000, 2000, 3000]);
    expect(axisTicks([-3, 8])).toEqual([-5, 0, 5, 10]);
    expect(axisTicks([0.1, 0.3])).toEqual([0, 0.1, 0.2, 0.3]);
    expect(axisTicks([0, 0])).toEqual([0, 1]);
  });

  it("shortens large numbers", () => {
    expect([0, 2500, 20000, 1500000].map(formatTick)).toEqual(["0", "2,500", "20K", "1.5M"]);
  });
});
