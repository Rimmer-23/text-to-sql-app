import { useCallback, useEffect, useState } from "react";

import { ApiError, api } from "../api/client";
import { newId } from "../ids";
import type { ChatMessage, ChatSummary, MessageError, QueryResponse } from "../types";
import { useActiveChatId } from "./useActiveChatId";

/** A question and what became of it. */
export type Turn = { key: string; question: string } & Outcome;

type Outcome =
  | { status: "pending" }
  | { status: "answered"; result: QueryResponse }
  | { status: "failed"; error: MessageError };

interface Thread {
  turns: Turn[];
  loadError?: string;
}

interface ChatIndex {
  /** The list is only valid for the workspace it was loaded from. */
  workspaceId: string | null;
  chats: ChatSummary[];
  error?: string;
}

const NO_CHATS: ChatSummary[] = [];

const hasCode = (error: unknown, code: string) => error instanceof ApiError && error.code === code;

const messageOf = (error: unknown, fallback: string) =>
  error instanceof ApiError ? error.message : fallback;

function toTurn(message: ChatMessage): Turn {
  const { id, question, result, error } = message;
  const base = { key: String(id), question };
  return result
    ? { ...base, status: "answered", result }
    : { ...base, status: "failed", error: error! };
}

/**
 * The workspace's chats: the list, and the turns of every chat opened so far. Each answer is
 * filed under its own chat and turn, so switching chats while the AI is thinking is safe.
 */
export function useChats(workspaceId: string | null, onWorkspaceMissing: () => void) {
  const [urlChatId, navigate] = useActiveChatId();
  const [index, setIndex] = useState<ChatIndex>({ workspaceId: null, chats: [] });
  const [threads, setThreads] = useState<Record<string, Thread>>({});

  const thread = urlChatId ? threads[urlChatId] : undefined;
  // Without a workspace there is nothing to load a chat from, e.g. an old link.
  const activeId = urlChatId && (thread || workspaceId) ? urlChatId : null;
  const mustLoad = activeId !== null && !thread;

  useEffect(() => {
    if (!workspaceId) return;
    let cancelled = false;
    const store = (loaded: ChatSummary[], error?: string) => {
      if (cancelled) return;
      setIndex((current) => {
        // Keep a chat that was started while the list was loading.
        const local = current.workspaceId === workspaceId ? current.chats : [];
        const added = local.filter((chat) => !loaded.some(({ id }) => id === chat.id));
        return { workspaceId, chats: [...added, ...loaded], error };
      });
    };
    api.listChats(workspaceId).then(
      ({ chats }) => store(chats),
      (error: unknown) => store([], messageOf(error, "Could not load your chats.")),
    );
    return () => {
      cancelled = true;
    };
  }, [workspaceId]);

  useEffect(() => {
    if (!workspaceId || !activeId || !mustLoad) return;
    let cancelled = false;
    const store = (loaded: Thread) => {
      if (!cancelled) setThreads((current) => ({ [activeId]: loaded, ...current }));
    };
    api.getChat(workspaceId, activeId).then(
      ({ messages }) => store({ turns: messages.map(toTurn) }),
      (error: unknown) => {
        if (cancelled) return;
        if (hasCode(error, "CHAT_NOT_FOUND")) {
          navigate(null, { replace: true });
        } else {
          store({ turns: [], loadError: messageOf(error, "Could not load this chat.") });
        }
      },
    );
    return () => {
      cancelled = true;
    };
  }, [workspaceId, activeId, mustLoad, navigate]);

  const settle = useCallback((chatId: string, key: string, outcome: Outcome) => {
    setThreads((current) => {
      const target = current[chatId];
      if (!target) return current; // deleted in the meantime
      const turns = target.turns.map((turn) =>
        turn.key === key ? { key, question: turn.question, ...outcome } : turn,
      );
      return { ...current, [chatId]: { turns } };
    });
  }, []);

  const ask = useCallback(
    async (question: string) => {
      if (!workspaceId) return;
      const chatId = activeId ?? newId();
      const key = newId();

      setThreads((current) => ({
        ...current,
        [chatId]: {
          turns: [...(current[chatId]?.turns ?? []), { key, question, status: "pending" }],
        },
      }));
      setIndex((current) => {
        const chats = current.workspaceId === workspaceId ? current.chats : [];
        const title = chats.find((chat) => chat.id === chatId)?.title ?? question;
        const updated = { id: chatId, title, updated_at: new Date().toISOString() };
        return {
          ...current,
          workspaceId,
          chats: [updated, ...chats.filter((chat) => chat.id !== chatId)],
        };
      });
      if (chatId !== activeId) navigate(chatId);

      try {
        const message = await api.askInChat(workspaceId, chatId, question);
        settle(chatId, key, { status: "answered", result: message.result! });
      } catch (err) {
        const error =
          err instanceof ApiError
            ? err
            : new ApiError("UNKNOWN_ERROR", "Something went wrong. Try again.", 0);
        if (error.code === "WORKSPACE_NOT_FOUND") onWorkspaceMissing();
        settle(chatId, key, { status: "failed", error });
      }
    },
    [workspaceId, activeId, navigate, settle, onWorkspaceMissing],
  );

  const remove = useCallback(
    async (chatId: string) => {
      if (!workspaceId) return;
      try {
        await api.deleteChat(workspaceId, chatId);
      } catch (error) {
        // Already gone, or its only question never reached the server: nothing left to delete.
        if (!hasCode(error, "CHAT_NOT_FOUND")) throw error;
      }
      setIndex((current) => ({
        ...current,
        chats: current.chats.filter((chat) => chat.id !== chatId),
      }));
      setThreads((current) =>
        Object.fromEntries(Object.entries(current).filter(([id]) => id !== chatId)),
      );
      if (chatId === activeId) navigate(null, { replace: true });
    },
    [workspaceId, activeId, navigate],
  );

  const indexIsCurrent = index.workspaceId === workspaceId;
  return {
    chats: indexIsCurrent ? index.chats : NO_CHATS,
    listError: indexIsCurrent ? index.error : undefined,
    activeId,
    turns: thread?.turns ?? [],
    loading: mustLoad,
    loadError: thread?.loadError,
    ask,
    open: navigate,
    remove,
  };
}
