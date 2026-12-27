import { motion } from "motion/react";
import { useEffect, useRef } from "react";

import type { Turn } from "../hooks/useChats";
import { EASE_OUT, prefersReducedMotion } from "../motion";
import { ChatTurn } from "./ChatTurn";

interface ThreadProps {
  turns: Turn[];
  onAsk: (question: string) => void;
}

/** One chat's questions and answers. Remount (via `key`) for each chat. */
export function Thread({ turns, onAsk }: ThreadProps) {
  const view = useRef<HTMLDivElement>(null);
  const latest = useRef<HTMLLIElement>(null);
  const opened = useRef(false);
  const latestKey = turns.at(-1)?.key;

  // A new question moves to the top, leaving the whole view for its answer. The last turn is as
  // tall as the view (see .turn in styles.css), so the page doesn't jump when the answer comes.
  useEffect(() => {
    const smooth = opened.current && !prefersReducedMotion();
    // Not scrollIntoView: that may scroll the page around the thread as well.
    view.current?.scrollTo?.({
      top: latest.current?.offsetTop,
      behavior: smooth ? "smooth" : "instant",
    });
    opened.current = true;
  }, [latestKey]);

  return (
    <motion.div
      ref={view}
      className="thread"
      tabIndex={-1}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={EASE_OUT}
    >
      <ol className="thread-turns">
        {turns.map((turn, index) => {
          const isLatest = index === turns.length - 1;
          return (
            <ChatTurn
              key={turn.key}
              ref={isLatest ? latest : undefined}
              turn={turn}
              onRetry={isLatest ? () => onAsk(turn.question) : undefined}
            />
          );
        })}
      </ol>
    </motion.div>
  );
}
