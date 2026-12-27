import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";

import { EASE_OUT, SPRING } from "../motion";

const hasFiles = (event: DragEvent) => event.dataTransfer?.types.includes("Files") ?? false;

/** Accepts files dropped anywhere in the window, and says so while they are dragged over it. */
export function DropOverlay({ onDrop }: { onDrop: (files: FileList) => void }) {
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    const over = (event: DragEvent) => {
      if (!hasFiles(event)) return;
      event.preventDefault();
      setDragging(true);
    };
    const leave = (event: DragEvent) => {
      // Moving between elements fires dragleave too; only leaving the window has no target.
      if (event.relatedTarget === null) setDragging(false);
    };
    const drop = (event: DragEvent) => {
      setDragging(false);
      if (!hasFiles(event)) return;
      event.preventDefault();
      onDrop(event.dataTransfer!.files);
    };
    window.addEventListener("dragover", over);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    return () => {
      window.removeEventListener("dragover", over);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
    };
  }, [onDrop]);

  return (
    <AnimatePresence>
      {dragging && (
        <motion.div
          className="drop-overlay"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={EASE_OUT}
        >
          <motion.p initial={{ scale: 0.92 }} animate={{ scale: 1 }} transition={SPRING}>
            Drop to add as tables
          </motion.p>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
