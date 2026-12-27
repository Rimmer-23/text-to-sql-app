import type { CellValue, QueryResponse } from "./types";

// Without it Excel reads the file in a legacy encoding and garbles characters like "é".
const UTF8_BOM = "\uFEFF";

/** Standard CSV (RFC 4180) with the values as stored: no rounding, empty cells for NULL. */
export function toCsv(columns: string[], rows: CellValue[][]): string {
  return [columns, ...rows].map((row) => row.map(csvField).join(",") + "\r\n").join("");
}

function csvField(value: CellValue): string {
  const text = value === null ? "" : String(value);
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

export function downloadCsv(filename: string, { columns, rows }: QueryResponse) {
  const blob = new Blob([UTF8_BOM, toCsv(columns, rows)], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  // Not right away: some browsers start reading the blob only after the click returns.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
