import { useId, useState } from "react";
import type { FormEvent, KeyboardEvent, Ref } from "react";

import { ArrowUpIcon, PaperclipIcon } from "./icons";

// Matches the backend's limit on QueryRequest.question.
const MAX_QUESTION_LENGTH = 2000;

interface ComposerProps {
  inputRef: Ref<HTMLTextAreaElement>;
  placeholder: string;
  /** There is nothing to ask about yet. */
  disabled: boolean;
  busy: boolean;
  onAsk: (question: string) => void;
  onAddFiles: () => void;
}

export function Composer({
  inputRef,
  placeholder,
  disabled,
  busy,
  onAsk,
  onAddFiles,
}: ComposerProps) {
  const inputId = useId();
  const [question, setQuestion] = useState("");
  const canAsk = !disabled && !busy && question.trim().length > 0;

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!canAsk) return;
    onAsk(question.trim());
    setQuestion("");
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter asks, Shift+Enter adds a line. Never interrupt an IME composition.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form className="composer" onSubmit={submit}>
      <button
        type="button"
        className="icon-button composer-attach"
        aria-label="Add files"
        title="Add CSV or Excel files"
        onClick={onAddFiles}
      >
        <PaperclipIcon />
      </button>
      <label htmlFor={inputId} className="visually-hidden">
        Question
      </label>
      <textarea
        ref={inputRef}
        id={inputId}
        className="composer-input"
        rows={1}
        maxLength={MAX_QUESTION_LENGTH}
        value={question}
        disabled={disabled}
        placeholder={placeholder}
        onChange={(event) => setQuestion(event.target.value)}
        onKeyDown={handleKeyDown}
      />
      <button type="submit" className="composer-send" aria-label="Ask" disabled={!canAsk}>
        <ArrowUpIcon />
      </button>
    </form>
  );
}
