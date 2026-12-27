import { useState } from "react";

import type { ChartData } from "../chartData";
import { plural } from "../format";
import { BarChart } from "./BarChart";
import { LineChart } from "./LineChart";

/** A result as a picture. The table above it stays, so every value can still be read there. */
export function ResultChart({ data }: { data: ChartData }) {
  const [selected, setSelected] = useState(0);
  const measure = data.measures[selected]!;
  const Chart = data.kind === "line" ? LineChart : BarChart;

  return (
    <figure className="chart" aria-label={`${measure.name} by ${data.labelColumn}`}>
      {data.measures.length > 1 ? (
        <div className="chart-measures" role="group" aria-label="Value to plot">
          {data.measures.map(({ name }, index) => (
            <button
              key={index}
              type="button"
              className="chart-measure"
              aria-pressed={index === selected}
              onClick={() => setSelected(index)}
            >
              {name}
            </button>
          ))}
        </div>
      ) : (
        <figcaption className="chart-title">{measure.name}</figcaption>
      )}
      <Chart key={selected} name={measure.name} points={measure.points} />
      {data.hiddenRows > 0 && (
        <p className="result-note">
          The chart shows the first {measure.points.length} rows, {plural(data.hiddenRows, "row")}{" "}
          more in the table.
        </p>
      )}
    </figure>
  );
}
