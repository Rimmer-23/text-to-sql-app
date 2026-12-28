import { motion } from "motion/react";

import { SPRING } from "../motion";
import { SampleDataButton } from "./SampleDataButton";

interface DropzoneProps {
  busy: boolean;
  onChoose: () => void;
  onCreateSample: () => void;
}

/** The first step of a new workspace. Files can be dropped anywhere, see DropOverlay. */
export function Dropzone({ busy, onChoose, onCreateSample }: DropzoneProps) {
  return (
    <motion.div
      className="dropzone"
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ ...SPRING, delay: 0.3 }}
    >
      <p className="dropzone-title">Drop CSV or Excel files here</p>
      <div className="dropzone-actions">
        <button type="button" className="button" disabled={busy} onClick={onChoose}>
          Choose files
        </button>
        <SampleDataButton className="button quiet" busy={busy} onCreate={onCreateSample} />
      </div>
      <p className="dropzone-hint">CSV files must be UTF-8 encoded.</p>
    </motion.div>
  );
}
