import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../api/client";

export type UploadState =
  | { status: "idle" }
  | { status: "uploading"; count: number }
  | { status: "done"; tables: string[] }
  | { status: "failed"; message: string };

const DONE_MESSAGE_MS = 4000;

/** Upload state shared by every way to add files: button, composer and drag and drop. */
export function useFileUpload(upload: (files: File[]) => Promise<string[]>) {
  const [state, setState] = useState<UploadState>({ status: "idle" });
  const busy = useRef(false);

  useEffect(() => {
    if (state.status !== "done") return;
    const timer = setTimeout(() => setState({ status: "idle" }), DONE_MESSAGE_MS);
    return () => clearTimeout(timer);
  }, [state]);

  const add = useCallback(
    async (list: FileList | null) => {
      const files = list ? Array.from(list) : [];
      if (files.length === 0 || busy.current) return;

      busy.current = true;
      setState({ status: "uploading", count: files.length });
      try {
        setState({ status: "done", tables: await upload(files) });
      } catch (error) {
        const message = error instanceof ApiError ? error.message : "Upload failed. Try again.";
        setState({ status: "failed", message });
      } finally {
        busy.current = false;
      }
    },
    [upload],
  );

  return { state, add };
}
