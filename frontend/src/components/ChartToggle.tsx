import { AnimatePresence, motion } from "motion/react";
import { useId, useRef, useState } from "react";

import type { ChartData } from "../chartData";
import { SPRING, prefersReducedMotion } from "../motion";
import { ResultChart } from "./ResultChart";
import { ChartIcon } from "./icons";

/** A chart only when asked for. Like SqlPreview, a button and its panel as siblings. */
export function ChartToggle({ data }: { data: ChartData }) {
  const panelId = useId();
  const panel = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);

  return (
    <>
      <button
        type="button"
        className="text-button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen(!open)}
      >
        <ChartIcon />
        {open ? "Hide chart" : "Show chart"}
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            ref={panel}
            id={panelId}
            className="answer-panel"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ ...SPRING, bounce: 0 }}
            onAnimationComplete={() => {
              // Below a long table the chart opens out of view, behind the question box.
              const behavior = prefersReducedMotion() ? "instant" : "smooth";
              panel.current?.scrollIntoView?.({ block: "nearest", behavior });
            }}
          >
            <ResultChart data={data} />
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
