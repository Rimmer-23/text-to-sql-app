import { vi } from "vitest";

export interface MockCall {
  method: string;
  path: string;
  body?: BodyInit | null;
}

interface MockReply {
  status: number;
  body?: unknown;
}

type Handler = (call: MockCall) => MockReply | Promise<MockReply>;

/**
 * Replaces global fetch with a tiny router over `METHOD /path` keys. A `*` in a key stands for
 * one path segment, e.g. an id made up by the app. Unknown routes fail loudly.
 */
export function mockFetch(routes: Record<string, Handler>) {
  const calls: MockCall[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const call: MockCall = {
      method: init?.method ?? "GET",
      path: String(input).replace(/^\/api/, ""),
      body: init?.body,
    };
    calls.push(call);
    const handler = findHandler(routes, `${call.method} ${call.path}`);
    if (!handler) throw new Error(`Unexpected request: ${call.method} ${call.path}`);
    const { status, body } = await handler(call);
    return new Response(body === undefined ? null : JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

function findHandler(routes: Record<string, Handler>, request: string): Handler | undefined {
  if (routes[request]) return routes[request];
  const segments = request.split("/");
  const key = Object.keys(routes).find((route) => {
    const parts = route.split("/");
    return (
      parts.length === segments.length &&
      parts.every((part, index) => part === "*" || part === segments[index])
    );
  });
  return key === undefined ? undefined : routes[key];
}

export const apiError = (code: string, message: string, status: number) => () => ({
  status,
  body: { error: { code, message } },
});
