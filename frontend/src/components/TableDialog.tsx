import { useEffect, useRef, useState } from "react";

import type { TableSchema } from "../types";
import { TablePreview } from "./TablePreview";
import { CloseIcon } from "./icons";

interface TableDialogProps {
  table: TableSchema | null;
  onClose: () => void;
}

/** A table's first rows, in a sheet that slides over the chat. */
export function TableDialog({ table, onClose }: TableDialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  // Keeps the content in place while the sheet slides out.
  const [shown, setShown] = useState(table);
  if (table && table !== shown) setShown(table);

  const open = table !== null;
  useEffect(() => {
    if (open) {
      dialog.current?.showModal();
    } else {
      dialog.current?.close();
    }
  }, [open]);

  return (
    <dialog
      ref={dialog}
      className="sheet"
      aria-labelledby="preview-title"
      onClose={onClose}
      onClick={(event) => {
        // The content fills the dialog, so a click on the element itself is on the backdrop.
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="sheet-content">
        <button
          type="button"
          className="icon-button sheet-close"
          aria-label="Close"
          onClick={onClose}
        >
          <CloseIcon />
        </button>
        {shown && <TablePreview table={shown} />}
      </div>
    </dialog>
  );
}
