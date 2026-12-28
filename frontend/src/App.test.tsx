import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { App } from "./App";
import { apiError, mockFetch } from "./test/fetchMock";
import type { TableSchema } from "./types";

const WORKSPACE = "11111111-1111-1111-1111-111111111111";

const SALES: TableSchema = {
  name: "sales",
  row_count: 120,
  columns: [
    { name: "city", original_name: "City", type: "TEXT" },
    { name: "amount", original_name: "Amount ($)", type: "INTEGER" },
  ],
  sample_rows: [
    ["Prague", 100],
    ["Brno", null],
    ["Ostrava", 40],
  ],
};

const CUSTOMERS: TableSchema = {
  name: "customers",
  row_count: 1,
  columns: [{ name: "name", original_name: "Name", type: "TEXT" }],
  sample_rows: [["John"]],
};

const schema = (tables: TableSchema[]) => () => ({
  status: 200,
  body: { workspace_id: WORKSPACE, tables },
});

const noChats = {
  [`GET /workspaces/${WORKSPACE}/chats`]: () => ({ status: 200, body: { chats: [] } }),
};

const tableButton = (name: string) => screen.findByRole("button", { name: new RegExp(`^${name}`) });

describe("App", () => {
  it("invites an upload when there is no workspace yet", () => {
    mockFetch({});
    render(<App />);
    expect(screen.getByRole("heading", { name: "Upload your data to get started" })).toBeVisible();
  });

  it("creates a workspace on first upload, remembers it and previews the table on request", async () => {
    const calls = mockFetch({
      ...noChats,
      "POST /workspaces": () => ({ status: 201, body: { workspace_id: WORKSPACE } }),
      [`POST /workspaces/${WORKSPACE}/files`]: () => ({
        status: 200,
        body: { tables: [{ ...SALES, source_file: "sales.csv" }] },
      }),
      [`GET /workspaces/${WORKSPACE}/schema`]: schema([SALES]),
    });
    render(<App />);

    await userEvent.upload(screen.getByTestId("file-input"), new File(["x"], "sales.csv"));

    expect(await screen.findByText("Added sales")).toBeVisible();
    expect(screen.getByRole("heading", { name: "What do you want to know?" })).toBeVisible();
    expect(localStorage.getItem("textToSql.workspaceId")).toBe(WORKSPACE);
    const requests = calls.map((call) => `${call.method} ${call.path}`);
    expect(requests.filter((request) => !request.endsWith("/chats"))).toEqual([
      "POST /workspaces",
      `POST /workspaces/${WORKSPACE}/files`,
      `GET /workspaces/${WORKSPACE}/schema`,
    ]);

    await userEvent.click(await tableButton("sales"));
    expect(screen.getByRole("dialog", { name: "sales" })).toBeVisible();
    const table = screen.getByRole("table");
    expect(within(table).getByRole("columnheader", { name: /Amount \(\$\)/ })).toBeVisible();
    expect(within(table).getAllByRole("row")).toHaveLength(4); // header + 3 sample rows
    expect(screen.getByText("Showing the first 3 rows of 120.")).toBeVisible();
  });

  it("restores the stored workspace and previews its tables", async () => {
    localStorage.setItem("textToSql.workspaceId", WORKSPACE);
    mockFetch({ ...noChats, [`GET /workspaces/${WORKSPACE}/schema`]: schema([CUSTOMERS, SALES]) });
    render(<App />);

    await userEvent.click(await tableButton("customers"));
    expect(screen.getByRole("dialog", { name: "customers" })).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await userEvent.click(await tableButton("sales"));
    expect(screen.getByRole("dialog", { name: "sales" })).toBeVisible();
  });

  it("forgets a workspace the server no longer has", async () => {
    localStorage.setItem("textToSql.workspaceId", WORKSPACE);
    mockFetch({
      [`GET /workspaces/${WORKSPACE}/schema`]: apiError("WORKSPACE_NOT_FOUND", "gone", 404),
      [`GET /workspaces/${WORKSPACE}/chats`]: apiError("WORKSPACE_NOT_FOUND", "gone", 404),
    });
    render(<App />);

    expect(
      await screen.findByRole("heading", { name: "Upload your data to get started" }),
    ).toBeVisible();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(localStorage.getItem("textToSql.workspaceId")).toBeNull();
  });

  it("shows the backend's message when an upload is rejected", async () => {
    localStorage.setItem("textToSql.workspaceId", WORKSPACE);
    mockFetch({
      ...noChats,
      [`GET /workspaces/${WORKSPACE}/schema`]: schema([]),
      [`POST /workspaces/${WORKSPACE}/files`]: apiError(
        "INVALID_FILE",
        "'report.csv': file must be UTF-8 encoded",
        400,
      ),
    });
    render(<App />);
    await waitFor(() => expect(screen.queryByText("Loading your data…")).not.toBeInTheDocument());

    await userEvent.upload(screen.getByTestId("file-input"), new File(["x"], "report.csv"));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "'report.csv': file must be UTF-8 encoded",
    );
  });

  it("removes a table only after confirmation", async () => {
    localStorage.setItem("textToSql.workspaceId", WORKSPACE);
    const calls = mockFetch({
      ...noChats,
      [`GET /workspaces/${WORKSPACE}/schema`]: schema([SALES, CUSTOMERS]),
      [`DELETE /workspaces/${WORKSPACE}/tables/sales`]: () => ({ status: 204 }),
    });
    render(<App />);

    await userEvent.click(await screen.findByRole("button", { name: "Remove sales" }));
    await userEvent.click(screen.getByRole("button", { name: "Keep" }));
    expect(calls.some((call) => call.method === "DELETE")).toBe(false);

    await userEvent.click(screen.getByRole("button", { name: "Remove sales" }));
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));

    await waitFor(() =>
      expect(screen.queryByRole("button", { name: /^sales/ })).not.toBeInTheDocument(),
    );
    expect(await tableButton("customers")).toBeVisible();
  });

  it("explains when the server can't be reached instead of asking for an upload", async () => {
    localStorage.setItem("textToSql.workspaceId", WORKSPACE);
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    render(<App />);

    expect(await screen.findByText("Your data didn't load")).toBeVisible();
    expect(screen.queryByText("Upload your data to get started")).not.toBeInTheDocument();
  });

  it("accepts files dropped anywhere", async () => {
    mockFetch({
      ...noChats,
      "POST /workspaces": () => ({ status: 201, body: { workspace_id: WORKSPACE } }),
      [`POST /workspaces/${WORKSPACE}/files`]: () => ({
        status: 200,
        body: { tables: [{ ...SALES, source_file: "sales.csv" }] },
      }),
      [`GET /workspaces/${WORKSPACE}/schema`]: schema([SALES]),
    });
    render(<App />);
    const dataTransfer = { types: ["Files"], files: [new File(["x"], "sales.csv")] };

    fireEvent.dragOver(document.body, { dataTransfer });
    expect(await screen.findByText("Drop to add as tables")).toBeVisible();
    fireEvent.drop(document.body, { dataTransfer });

    expect(await screen.findByText("Added sales")).toBeVisible();
    await waitFor(() =>
      expect(screen.queryByText("Drop to add as tables")).not.toBeInTheDocument(),
    );
  });

  it("creates sample data in a new workspace, and again once there is data", async () => {
    const topics = ["Night ferry for owls", "Moon mail"];
    const sample = { ...SALES, source_file: "sample data" };
    const calls = mockFetch({
      ...noChats,
      "POST /workspaces": () => ({ status: 201, body: { workspace_id: WORKSPACE } }),
      [`POST /workspaces/${WORKSPACE}/sample-data`]: () => ({
        status: 200,
        body: { topic: topics.shift(), tables: [sample] },
      }),
      [`GET /workspaces/${WORKSPACE}/schema`]: schema([SALES]),
    });
    render(<App />);

    await userEvent.click(screen.getByRole("button", { name: "Create sample data" }));
    expect(await screen.findByText("Night ferry for owls. Added sales")).toBeVisible();
    expect(await tableButton("sales")).toBeVisible();

    await userEvent.click(await screen.findByRole("button", { name: "Create sample data" }));
    expect(await screen.findByText("Moon mail. Added sales")).toBeVisible();
    expect(calls.filter((call) => call.path === "/workspaces")).toHaveLength(1);
  });

  it("shows why sample data could not be created", async () => {
    localStorage.setItem("textToSql.workspaceId", WORKSPACE);
    mockFetch({
      ...noChats,
      [`GET /workspaces/${WORKSPACE}/schema`]: schema([]),
      [`POST /workspaces/${WORKSPACE}/sample-data`]: apiError("AI_ERROR", "Quota reached.", 502),
    });
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: "Create sample data" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Quota reached.");
    expect(screen.getByRole("button", { name: "Create sample data" })).toBeEnabled();
  });

  it("switches the theme and remembers it", async () => {
    mockFetch({});
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: "Switch to dark theme" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem("textToSql.theme")).toBe("dark");
    await userEvent.click(screen.getByRole("button", { name: "Switch to light theme" }));
    expect(document.documentElement.dataset.theme).toBe("light");
  });
});
