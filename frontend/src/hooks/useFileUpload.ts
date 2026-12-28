import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "../api/client";
import type { SampleDataResponse } from "../types";

export type UploadState =
  | { status: "idle" }
  | { status: "uploading"; count: number }
  | { status: "inventing" }
  | { status: "done"; tables: string[]; topic?: string }
  | { status: "failed"; message: string };

const DONE_MESSAGE_MS = 4000;

/** State shared by every way to add tables: buttons, composer, drag and drop, sample data. */
export function useFileUpload(
  upload: (files: File[]) => Promise<string[]>,
  createSampleData: () => Promise<SampleDataResponse>,
) {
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

  const invent = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    setState({ status: "inventing" });
    try {
      const { topic, tables } = await createSampleData();
      setState({ status: "done", topic, tables: tables.map((table) => table.name) });
    } catch (error) {
      const message =
        error instanceof ApiError ? error.message : "Could not create sample data. Try again.";
      setState({ status: "failed", message });
    } finally {
      busy.current = false;
    }
  }, [createSampleData]);

  return { state, busy: state.status === "uploading" || state.status === "inventing", add, invent };
}
