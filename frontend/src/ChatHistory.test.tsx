import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { App } from "./App";
import { apiError, mockFetch } from "./test/fetchMock";
import type { MockCall } from "./test/fetchMock";
import type { ChatMessage, ChatSummary, TableSchema } from "./types";

const WORKSPACE = "33333333-3333-4333-8333-333333333333";
const CHATS = `/workspaces/${WORKSPACE}/chats`;
const REVENUE = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const CUSTOMERS = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";

const SALES: TableSchema = {
  name: "sales",
  row_count: 120,
  columns: [{ name: "city", original_name: "City", type: "TEXT" }],
  sample_rows: [["Prague"]],
};

const now = new Date().toISOString();
const STORED: ChatSummary[] = [
  { id: REVENUE, title: "Revenue by city", updated_at: now },
  { id: CUSTOMERS, title: "Top customers", updated_at: "2020-01-01T10:00:00.000+00:00" },
];

function message(question: string, rows: ChatMessage["result"] | null, id = 1): ChatMessage {
  const error = { code: "AI_ERROR" as const, message: "no such data", status: 422, sql: null };
  return { id, question, created_at: now, result: rows, error: rows ? null : error };
}

const answer = (value: string) => ({
  sql: `SELECT '${value}'`,
  columns: ["city", "n"],
  rows: [[value, 1]],
  row_count: 1,
  truncated: false,
});

const questionOf = (call: MockCall) => JSON.parse(String(call.body)).question as string;

function renderApp(routes: Parameters<typeof mockFetch>[0] = {}) {
  localStorage.setItem("textToSql.workspaceId", WORKSPACE);
  const calls = mockFetch({
    [`GET /workspaces/${WORKSPACE}/schema`]: () => ({
      status: 200,
      body: { workspace_id: WORKSPACE, tables: [SALES] },
    }),
    [`GET ${CHATS}`]: () => ({ status: 200, body: { chats: STORED } }),
    [`GET ${CHATS}/${REVENUE}`]: () => ({
      status: 200,
      body: {
        ...STORED[0],
        messages: [
          message("Revenue by city", answer("Brno")),
          message("And the weather?", null, 2),
        ],
      },
    }),
    [`GET ${CHATS}/${CUSTOMERS}`]: () => ({
      status: 200,
      body: { ...STORED[1], messages: [message("Top customers", answer("Prague"))] },
    }),
    [`POST ${CHATS}/*/messages`]: (call) => ({
      status: 200,
      body: message(questionOf(call), answer(`re: ${questionOf(call)}`), 9),
    }),
    ...routes,
  });
  render(<App />);
  return calls;
}

const chatList = () => screen.getByRole("navigation", { name: "Chats" });
const chatButton = (name: string) => within(chatList()).findByRole("button", { name });

async function ask(question: string) {
  await userEvent.type(screen.getByRole("textbox", { name: "Question" }), `${question}{Enter}`);
}

describe("chat history", () => {
  it("lists chats by age and opens one with its answers and errors", async () => {
    renderApp();
    await userEvent.click(await chatButton("Revenue by city"));

    expect(await screen.findByRole("article", { name: "Revenue by city" })).toBeVisible();
    expect(screen.getByRole("cell", { name: "Brno" })).toBeVisible();
    expect(screen.getByRole("alert")).toHaveTextContent("no such data");
    expect(await chatButton("Revenue by city")).toHaveAttribute("aria-current", "true");
    expect(window.location.hash).toBe(`#/chat/${REVENUE}`);
    expect(
      within(chatList())
        .getAllByRole("heading")
        .map((heading) => heading.textContent),
    ).toEqual(["Today", "Older"]);
  });

  it("reopens the chat from the URL and follows the back button", async () => {
    window.history.replaceState(null, "", `/#/chat/${CUSTOMERS}`);
    renderApp();
    expect(await screen.findByRole("cell", { name: "Prague" })).toBeVisible();

    await userEvent.click(await chatButton("Revenue by city"));
    expect(await screen.findByRole("cell", { name: "Brno" })).toBeVisible();

    act(() => window.history.back());
    expect(await screen.findByRole("cell", { name: "Prague" })).toBeVisible();
  });

  it("starts empty when the chat in the URL no longer exists", async () => {
    window.history.replaceState(null, "", `/#/chat/${CUSTOMERS}`);
    renderApp({ [`GET ${CHATS}/${CUSTOMERS}`]: apiError("CHAT_NOT_FOUND", "gone", 404) });
    expect(await screen.findByRole("heading", { name: "What do you want to know?" })).toBeVisible();
    expect(window.location.hash).toBe("");
  });

  it("keeps a conversation in one chat, and New chat starts another", async () => {
    const calls = renderApp();
    await screen.findByRole("heading", { name: "What do you want to know?" });

    await ask("first");
    expect(await screen.findByRole("cell", { name: "re: first" })).toBeVisible();
    await ask("follow-up");
    expect(await screen.findByRole("cell", { name: "re: follow-up" })).toBeVisible();
    expect(screen.getByRole("cell", { name: "re: first" })).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "New chat" }));
    expect(await screen.findByRole("heading", { name: "What do you want to know?" })).toBeVisible();
    await ask("other topic");
    await screen.findByRole("cell", { name: "re: other topic" });

    const [first, second, third] = calls
      .filter((call) => call.method === "POST")
      .map((call) => call.path);
    expect(second).toBe(first);
    expect(third).not.toBe(first);
    expect(await chatButton("first")).toBeVisible();
    expect(await chatButton("other topic")).toHaveAttribute("aria-current", "true");
  });

  it("files a slow answer under the chat it belongs to", async () => {
    let finish = () => {};
    const gate = new Promise<void>((resolve) => (finish = resolve));
    renderApp({
      [`POST ${CHATS}/*/messages`]: async () => {
        await gate;
        return { status: 200, body: message("slow", answer("late"), 9) };
      },
    });
    await screen.findByRole("heading", { name: "What do you want to know?" });
    await ask("slow");
    expect(await screen.findByText("Writing and running the query…")).toBeVisible();

    await userEvent.click(await chatButton("Top customers"));
    expect(await screen.findByRole("cell", { name: "Prague" })).toBeVisible();
    await act(async () => finish());
    expect(screen.queryByRole("cell", { name: "late" })).not.toBeInTheDocument();

    await userEvent.click(await chatButton("slow"));
    expect(await screen.findByRole("cell", { name: "late" })).toBeVisible();
  });

  it("deletes a chat only after confirmation and leaves it", async () => {
    const calls = renderApp({ [`DELETE ${CHATS}/${REVENUE}`]: () => ({ status: 204 }) });
    await userEvent.click(await chatButton("Revenue by city"));
    await screen.findByRole("cell", { name: "Brno" });

    await userEvent.click(await chatButton("Delete Revenue by city"));
    expect(calls.some((call) => call.method === "DELETE")).toBe(false);
    await userEvent.click(await chatButton("Delete"));

    expect(await screen.findByRole("heading", { name: "What do you want to know?" })).toBeVisible();
    await waitFor(() =>
      expect(within(chatList()).queryByText("Revenue by city")).not.toBeInTheDocument(),
    );
    expect(await chatButton("Top customers")).toBeVisible();
  });
});
