import type { TableSchema } from "./types";

const MAX_SUGGESTIONS = 3;

/** Starter questions that work for any data: one per table, or both kinds for a single table. */
export function suggestQuestions(tables: TableSchema[]): string[] {
  const count = (table: TableSchema) => `How many rows are in ${table.name}?`;
  const show = (table: TableSchema) => `Show 10 rows from ${table.name}`;
  const questions =
    tables.length === 1
      ? [show(tables[0]!), count(tables[0]!)]
      : tables.map((table, index) => (index % 2 === 0 ? show(table) : count(table)));
  return questions.slice(0, MAX_SUGGESTIONS);
}
