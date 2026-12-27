import { AnimatePresence, motion } from "motion/react";
import { useEffect, useId, useState } from "react";

import { SPRING } from "../motion";
import { ChevronIcon } from "./icons";

interface SqlPreviewProps {
  sql: string;
  /** Open by default, e.g. when the query failed and the SQL explains why. */
  initiallyOpen?: boolean;
}

/**
 * The generated SQL, collapsed by default: there for trust and debugging, not in the way.
 * Renders a button and, as its sibling, the panel, so the button can sit in a row of actions.
 */
export function SqlPreview({ sql, initiallyOpen = false }: SqlPreviewProps) {
  const panelId = useId();
  const [open, setOpen] = useState(initiallyOpen);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2000);
    return () => clearTimeout(timer);
  }, [copied]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(sql);
      setCopied(true);
    } catch {
      // Clipboard can be unavailable (insecure context, denied permission); the SQL stays
      // selectable by hand.
    }
  }

  return (
    <>
      <button
        type="button"
        className="text-button sql-toggle"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen(!open)}
      >
        <ChevronIcon />
        SQL query
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            id={panelId}
            className="answer-panel"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ ...SPRING, bounce: 0 }}
          >
            <div className="sql-body">
              <pre className="sql-code">
                <code>{sql}</code>
              </pre>
              <button type="button" className="small-button quiet" onClick={copy}>
                {copied ? "Copied" : "Copy"}
              </button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
