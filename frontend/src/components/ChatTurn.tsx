import { motion } from "motion/react";
import { useId, useState } from "react";
import type { Ref } from "react";

import { chartFor } from "../chartData";
import { downloadCsv } from "../csv";
import { plural } from "../format";
import type { Turn } from "../hooks/useChats";
import { SPRING } from "../motion";
import type { QueryResponse } from "../types";
import { ChartToggle } from "./ChartToggle";
import { Mark } from "./Mark";
import { QueryError } from "./QueryError";
import { ResultTable } from "./ResultTable";
import { SingleValue } from "./SingleValue";
import { SqlPreview } from "./SqlPreview";
import { DownloadIcon } from "./icons";

interface ChatTurnProps {
  ref?: Ref<HTMLLIElement>;
  turn: Turn;
  /** Set for the latest turn only: asking an old question again would land at the end. */
  onRetry?: () => void;
}

export function ChatTurn({ ref, turn, onRetry }: ChatTurnProps) {
  const questionId = useId();
  // Only an answer that arrives in front of the user is animated, not one from the history.
  const [live] = useState(turn.status === "pending");

  const isSingle = turn.status === "answered" && isSingleValue(turn.result);

  const chart = turn.status === "answered" ? chartFor(turn.result) : null;

  return (
    <li ref={ref} className="turn" data-live={live || undefined}>
      <article aria-labelledby={questionId} aria-busy={turn.status === "pending"}>
        <motion.h2
          id={questionId}
          className="question"
          initial={live && { opacity: 0, y: 48, scale: 0.94 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={SPRING}
        >
          {turn.question}
        </motion.h2>

        <motion.div
          className="answer"
          initial={live && { opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.3, delay: live ? 0.2 : 0 }}
        >
          <Mark state={turn.status === "pending" ? "thinking" : undefined} />
          <div className="answer-body">
            {turn.status === "answered" && turn.result.explanation && (
              <p className="answer-explanation">{turn.result.explanation}</p>
            )}
            {turn.status === "answered" &&
              turn.result.notes?.map((note) => (
                <p key={note} className="answer-note">
                  {note}
                </p>
              ))}
            {/* Next to a single value "1 row" says nothing new, but it still announces the answer. */}
            <p className={isSingle ? "visually-hidden" : "answer-status"} aria-live="polite">
              {turn.status === "pending" && (
                <span className="shimmer">Writing and running the query…</span>
              )}
              {turn.status === "answered" && summary(turn.result)}
            </p>

            {turn.status === "answered" && (
              <>
                {isSingle ? (
                  <SingleValue label={turn.result.columns[0]!} value={turn.result.rows[0]![0]!} />
                ) : (
                  <ResultTable result={turn.result} />
                )}
                <div className="answer-actions">
                  {chart && <ChartToggle data={chart} />}
                  <SqlPreview sql={turn.result.sql} />
                  {turn.result.row_count > 0 && (
                    <button
                      type="button"
                      className="text-button"
                      onClick={() => downloadCsv("query-result.csv", turn.result)}
                    >
                      <DownloadIcon />
                      Download CSV
                    </button>
                  )}
                </div>
              </>
            )}

            {turn.status === "failed" && (
              <>
                <QueryError error={turn.error} />
                <div className="answer-actions">
                  {/* 422: the data has no answer to this question, however often it is asked. */}
                  {onRetry && turn.error.status !== 422 && (
                    <button type="button" className="small-button" onClick={onRetry}>
                      Ask again
                    </button>
                  )}
                  {turn.error.sql && <SqlPreview sql={turn.error.sql} initiallyOpen />}
                </div>
              </>
            )}
          </div>
        </motion.div>
      </article>
    </li>
  );
}

const isSingleValue = ({ rows, columns }: QueryResponse) =>
  rows.length === 1 && columns.length === 1 && rows[0]![0] !== null;

function summary({ row_count, truncated }: QueryResponse): string {
  return truncated ? `First ${plural(row_count, "row")}` : plural(row_count, "row");
}
