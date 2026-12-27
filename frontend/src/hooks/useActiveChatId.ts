import { useCallback, useEffect, useState } from "react";

const CHAT_HASH = /^#\/chat\/([0-9a-f-]{36})$/;

const readHash = () => CHAT_HASH.exec(window.location.hash)?.[1] ?? null;

/** The open chat lives in the URL, so reload and the back button work. `null` is a new chat. */
export function useActiveChatId() {
  const [chatId, setChatId] = useState(readHash);

  useEffect(() => {
    const sync = () => setChatId(readHash());
    window.addEventListener("popstate", sync);
    return () => window.removeEventListener("popstate", sync);
  }, []);

  const navigate = useCallback((id: string | null, options?: { replace: boolean }) => {
    const url = id ? `#/chat/${id}` : window.location.pathname + window.location.search;
    if (options?.replace) {
      window.history.replaceState(null, "", url);
    } else {
      window.history.pushState(null, "", url);
    }
    setChatId(id);
  }, []);

  return [chatId, navigate] as const;
}
