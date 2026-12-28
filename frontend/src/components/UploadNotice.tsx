import { AnimatePresence, motion } from "motion/react";

import { plural } from "../format";
import type { UploadState } from "../hooks/useFileUpload";
import { SPRING } from "../motion";
import { Mark } from "./Mark";

/** Progress and outcome of adding tables, right above the question box. */
export function UploadNotice({ state }: { state: UploadState }) {
  return (
    <div className="notice-slot" aria-live="polite">
      <AnimatePresence mode="wait" initial={false}>
        {state.status !== "idle" && (
          <motion.p
            key={state.status}
            className="notice"
            data-status={state.status}
            role={state.status === "failed" ? "alert" : undefined}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, transition: { duration: 0.12 } }}
            transition={SPRING}
          >
            {(state.status === "uploading" || state.status === "inventing") && (
              <Mark state="thinking" />
            )}
            <span>{describe(state)}</span>
          </motion.p>
        )}
      </AnimatePresence>
    </div>
  );
}

function describe(state: Exclude<UploadState, { status: "idle" }>): string {
  switch (state.status) {
    case "uploading":
      return `Uploading ${plural(state.count, "file")}…`;
    case "inventing":
      return "Inventing sample data…";
    case "done": {
      const added = `Added ${state.tables.join(", ")}`;
      return state.topic ? `${state.topic}. ${added}` : added;
    }
    case "failed":
      return state.message;
  }
}
