import { columnFormats, formatCell } from "../tableData";
import type { CellValue } from "../types";

// Longer values (a name, an email) would break awkwardly at the display size.
const MAX_DISPLAY_CHARS = 14;

/** A result of one row and one column is a plain answer, so it is shown as one. */
export function SingleValue({ label, value }: { label: string; value: CellValue }) {
  const text = formatCell(value, columnFormats([[value]], 1)[0]);
  return (
    <figure className="single-value">
      <p className="single-value-text" data-long={text.length > MAX_DISPLAY_CHARS || undefined}>
        {text}
      </p>
      <figcaption className="single-value-label">{label}</figcaption>
    </figure>
  );
}
