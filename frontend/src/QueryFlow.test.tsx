import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { App } from "./App";
import { apiError, mockFetch } from "./test/fetchMock";
import type { MockCall } from "./test/fetchMock";
import type { ChatMessage, QueryResponse, TableSchema } from "./types";

const WORKSPACE = "22222222-2222-2222-2222-222222222222";
const ASK = `POST /workspaces/${WORKSPACE}/chats/*/messages`;

const SALES: TableSchema = {
  name: "sales",
  row_count: 120,
  columns: [
    { name: "city", original_name: "City", type: "TEXT" },
    { name: "amount", original_name: "Amount ($)", type: "REAL" },
  ],
  sample_rows: [["Prague", 100.5]],
};

function result(overrides: Partial<QueryResponse> = {}): { status: number; body: ChatMessage } {
  const rows = overrides.rows ?? [
    ["Brno", 310],
    ["Prague", 180.5],
  ];
  return {
    status: 200,
    body: {
      id: 1,
      question: "",
      created_at: "2026-01-01T10:00:00.000+00:00",
      error: null,
      result: {
        sql: "SELECT\n  city,\n  SUM(amount) AS total\nFROM sales\nGROUP BY\n  city\nLIMIT 1000",
        columns: ["city", "total"],
        rows,
        row_count: rows.length,
        truncated: false,
        ...overrides,
      },
    },
  };
}

const questionOf = (call: MockCall) => JSON.parse(String(call.body)).question as string;

async function renderWithData(onQuery: (call: MockCall) => { status: number; body?: unknown }) {
  localStorage.setItem("textToSql.workspaceId", WORKSPACE);
  const calls = mockFetch({
    [`GET /workspaces/${WORKSPACE}/schema`]: () => ({
      status: 200,
      body: { workspace_id: WORKSPACE, tables: [SALES] },
    }),
    [`GET /workspaces/${WORKSPACE}/chats`]: () => ({ status: 200, body: { chats: [] } }),
    [ASK]: onQuery,
  });
  render(<App />);
  await waitFor(() => expect(questionBox()).toBeEnabled());
  return calls;
}

const questionBox = () => screen.getByRole("textbox", { name: "Question" });

async function ask(question: string) {
  await userEvent.clear(questionBox());
  await userEvent.type(questionBox(), question);
  await userEvent.click(screen.getByRole("button", { name: "Ask" }));
}

describe("asking questions", () => {
  it("is not possible until there is data", () => {
    mockFetch({});
    render(<App />);
    expect(screen.queryByRole("textbox", { name: "Question" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Choose files" })).toBeVisible();
  });

  it("shows the answer as a table, with the SQL collapsed", async () => {
    const calls = await renderWithData(() => result());

    await ask("  Total amount by city  ");

    expect(await screen.findByRole("heading", { name: "Total amount by city" })).toBeVisible();
    expect(questionOf(calls.at(-1)!)).toBe("Total amount by city");
    expect(screen.getByText("2 rows")).toBeVisible();

    const table = screen.getByRole("table", { name: "Query result" });
    expect(
      within(table)
        .getAllByRole("row")
        .map((row) => row.textContent),
    ).toEqual(["citytotal", "Brno310.0", "Prague180.5"]); // decimals padded per column

    expect(screen.queryByText(/GROUP BY/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "SQL query" }));
    expect(screen.getByText(/GROUP BY/)).toBeVisible();

    expect(questionBox()).toHaveValue(""); // ready for a follow-up
  });

  it("asks with Enter and adds a line with Shift+Enter", async () => {
    const calls = await renderWithData(() => result());
    await userEvent.type(questionBox(), "first line{Shift>}{Enter}{/Shift}second");
    expect(calls.filter((call) => call.method === "POST")).toHaveLength(0);

    await userEvent.type(questionBox(), "{Enter}");
    expect(await screen.findByRole("heading", { name: /first line\s+second/ })).toBeVisible();
  });

  it("shows a single value as a plain answer", async () => {
    await renderWithData(() => result({ columns: ["order_count"], rows: [[104]] }));
    await ask("How many orders?");

    expect(await screen.findByText("104")).toBeVisible();
    expect(screen.getByText("order_count")).toBeVisible();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("explains the answer in plain words when the AI did", async () => {
    await renderWithData(() => result({ explanation: "Adds up all sales, refunds included." }));
    await ask("Total amount by city");
    expect(await screen.findByText("Adds up all sales, refunds included.")).toBeVisible();
  });

  it("says when a value from the question is not in the data", async () => {
    const note = 'No row has "canceled" in status. It has: Cancelled, Delivered.';
    await renderWithData(() => result({ columns: ["n"], rows: [[0]], notes: [note] }));
    await ask("How many were canceled?");
    expect(await screen.findByText(note)).toBeVisible();
  });

  it("draws a chart only when asked to", async () => {
    await renderWithData(() => result());
    await ask("Total amount by city");
    const button = await screen.findByRole("button", { name: "Show chart" });
    expect(screen.queryByRole("figure")).not.toBeInTheDocument();

    await userEvent.click(button);
    const chart = screen.getByRole("figure", { name: "total by city" });
    expect(
      within(chart)
        .getAllByRole("listitem")
        .map((bar) => bar.textContent),
    ).toEqual(["Brno310.0", "Prague180.5"]);

    await userEvent.click(screen.getByRole("button", { name: "Hide chart" }));
    await waitFor(() => expect(screen.queryByRole("figure")).not.toBeInTheDocument());
  });

  it("switches the chart between measures and reads a line with the keyboard", async () => {
    await renderWithData(() =>
      result({
        columns: ["month", "orders", "revenue"],
        rows: [
          ["2025-01", 1, 10.5],
          ["2025-02", 2, 20],
          ["2025-03", 3, 30],
        ],
      }),
    );
    await ask("By month");
    await userEvent.click(await screen.findByRole("button", { name: "Show chart" }));
    await userEvent.click(screen.getByRole("button", { name: "revenue" }));

    const line = screen.getByRole("img", { name: "Line chart of revenue, 2025-01 to 2025-03" });
    line.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByText("10.5", { selector: "strong" })).toBeVisible();
    await userEvent.keyboard("{End}");
    expect(screen.getByText("30.0", { selector: "strong" })).toBeVisible();
  });

  it("offers no chart when there is nothing to compare", async () => {
    await renderWithData(() => result({ columns: ["city"], rows: [["Brno"], ["Prague"]] }));
    await ask("Cities");
    await screen.findByRole("table", { name: "Query result" });
    expect(screen.queryByRole("button", { name: "Show chart" })).not.toBeInTheDocument();
  });

  it("asks a suggested question", async () => {
    const calls = await renderWithData(() => result());
    await userEvent.click(screen.getByRole("button", { name: "How many rows are in sales?" }));

    await screen.findByRole("table", { name: "Query result" });
    expect(questionOf(calls.at(-1)!)).toBe("How many rows are in sales?");
    expect(screen.queryByRole("list", { name: "Suggested questions" })).not.toBeInTheDocument();
  });

  it("pages through long results 50 rows at a time", async () => {
    const rows = Array.from({ length: 120 }, (_, i) => [`order ${i + 1}`, i + 1]);
    await renderWithData(() => result({ rows }));
    await ask("All orders");

    const table = await screen.findByRole("table", { name: "Query result" });
    expect(within(table).getAllByRole("row")).toHaveLength(51); // header + 50
    expect(screen.getByText("Rows 1–50 of 120")).toBeVisible();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();

    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("Rows 101–120 of 120")).toBeVisible();
    expect(within(table).getAllByRole("row")).toHaveLength(21);
    expect(within(table).getAllByRole("row")[1]).toHaveTextContent("order 101");
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  it("keeps earlier answers when a new one starts on its first page", async () => {
    const rows = Array.from({ length: 60 }, (_, i) => [`row ${i}`, i]);
    await renderWithData(() => result({ rows }));
    await ask("first");
    await screen.findByText("Rows 1–50 of 60");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));

    await ask("second");
    expect(await screen.findByRole("heading", { name: "second" })).toBeVisible();
    expect(await screen.findByText("Rows 1–50 of 60")).toBeVisible();
    expect(screen.getByText("Rows 51–60 of 60")).toBeVisible();
  });

  it("says when the result was cut off", async () => {
    const rows = Array.from({ length: 1000 }, (_, i) => [`row ${i}`, i]);
    await renderWithData(() => result({ rows, truncated: true }));
    await ask("Everything");

    expect(await screen.findByText("First 1,000 rows")).toBeVisible();
    expect(screen.getByText(/Only the first 1,000 rows are shown/)).toBeVisible();
  });

  it("downloads every row of the result as CSV, not just the visible page", async () => {
    const createObjectURL = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:csv");
    vi.spyOn(URL, "revokeObjectURL").mockReturnValue();
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockReturnValue();
    const rows = Array.from({ length: 60 }, (_, i) => [`row ${i}`, i]);
    await renderWithData(() => result({ rows }));
    await ask("Everything");

    await userEvent.click(await screen.findByRole("button", { name: "Download CSV" }));

    expect(click).toHaveBeenCalledOnce();
    expect(click.mock.contexts[0]).toHaveAttribute("download", "query-result.csv");
    const csv = await (createObjectURL.mock.calls[0]![0] as Blob).text();
    expect(csv.trimEnd().split("\r\n")).toHaveLength(61); // header + all rows
  });

  it("says when nothing matches", async () => {
    await renderWithData(() => result({ rows: [] }));
    await ask("Sales in Vienna");
    expect(await screen.findByText("No rows match this question.")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Download CSV" })).not.toBeInTheDocument();
  });

  it("explains a failed query and shows the SQL that failed", async () => {
    await renderWithData(() => ({
      status: 400,
      body: {
        error: {
          code: "SQL_EXECUTION_ERROR",
          message: "no such column: town",
          sql: "SELECT town FROM sales",
        },
      },
    }));
    await ask("Sales by town");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The generated query failed");
    expect(alert).toHaveTextContent("no such column: town");
    expect(alert).toHaveTextContent("Try rephrasing the question.");
    expect(screen.getByText("SELECT town FROM sales")).toBeVisible(); // opened for the failure
  });

  it("passes on the AI's reason when the data can't answer", async () => {
    await renderWithData(apiError("AI_ERROR", "The data has no weather information", 422));
    await ask("Will it rain tomorrow?");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("This question can't be answered from your data");
    expect(alert).toHaveTextContent("The data has no weather information");
    expect(screen.queryByRole("button", { name: "Ask again" })).not.toBeInTheDocument();
  });

  it("asks a failed question again", async () => {
    let attempts = 0;
    const calls = await renderWithData(() =>
      ++attempts === 1 ? apiError("AI_ERROR", "overloaded", 502)() : result(),
    );
    await ask("Total amount by city");
    await userEvent.click(await screen.findByRole("button", { name: "Ask again" }));

    expect(await screen.findByRole("table", { name: "Query result" })).toBeVisible();
    expect(calls.filter((call) => call.method === "POST").map(questionOf)).toEqual([
      "Total amount by city",
      "Total amount by city",
    ]);
    expect(screen.queryByRole("button", { name: "Ask again" })).not.toBeInTheDocument();
  });

  it("explains an AI setup problem", async () => {
    await renderWithData(apiError("AI_ERROR", "AI_API_KEY is not set in backend/.env", 500));
    await ask("Total amount by city");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The AI service didn't answerAI_API_KEY is not set in backend/.env",
    );
  });

  it("points to the backend terminal when the server crashes", async () => {
    await renderWithData(() => ({ status: 500, body: "Internal Server Error" }));
    await ask("how many customers live in prague?");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The server hit an unexpected error");
    expect(alert).toHaveTextContent("Details are in the terminal where the backend runs.");
  });
});
