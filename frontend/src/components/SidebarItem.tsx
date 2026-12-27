import { motion } from "motion/react";
import { useState } from "react";

import { ApiError } from "../api/client";
import { SPRING } from "../motion";
import { CloseIcon } from "./icons";

interface SidebarItemProps {
  title: string;
  meta?: string;
  /** Tables are identifiers and set in the data typeface; chat titles are prose. */
  mono?: boolean;
  selected?: boolean;
  /** "Delete" or "Remove". */
  removeVerb: string;
  removeQuestion: string;
  onSelect: () => void;
  onRemove: () => Promise<void>;
}

/** A chat or a table: opens on click, and is removed only after an inline confirmation. */
export function SidebarItem({
  title,
  meta,
  mono,
  selected,
  removeVerb,
  removeQuestion,
  onSelect,
  onRemove,
}: SidebarItemProps) {
  const [confirming, setConfirming] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    setRemoving(true);
    setError(null);
    try {
      await onRemove();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "That didn't work. Try again.");
      setRemoving(false);
      setConfirming(false);
    }
  }

  return (
    <motion.li
      className="item"
      layout="position"
      initial={{ opacity: 0, x: -12 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0, x: -12, transition: { duration: 0.15 } }}
      transition={SPRING}
    >
      {selected && (
        <motion.span className="item-highlight" layoutId="open-chat" transition={SPRING} />
      )}
      {confirming ? (
        <div className="item-confirm" role="group" aria-label={`${removeVerb} ${title}?`}>
          <span className="item-confirm-text">{removeQuestion}</span>
          <button type="button" className="small-button" disabled={removing} onClick={remove}>
            {removing ? "Wait…" : removeVerb}
          </button>
          <button
            type="button"
            className="small-button quiet"
            autoFocus
            disabled={removing}
            onClick={() => setConfirming(false)}
          >
            Keep
          </button>
        </div>
      ) : (
        <>
          <button
            type="button"
            className="item-select"
            aria-current={selected || undefined}
            title={title}
            onClick={onSelect}
          >
            <span className="item-title" data-mono={mono || undefined}>
              {title}
            </span>
            {meta && <span className="item-meta">{meta}</span>}
          </button>
          <button
            type="button"
            className="icon-button item-remove"
            aria-label={`${removeVerb} ${title}`}
            onClick={() => setConfirming(true)}
          >
            <CloseIcon />
          </button>
        </>
      )}
      {error && (
        <p className="item-error" role="alert">
          {error}
        </p>
      )}
    </motion.li>
  );
}
