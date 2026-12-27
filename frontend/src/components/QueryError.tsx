import type { MessageError } from "../types";

/** What went wrong with a question, in terms of what the user can do about it. */
export function QueryError({ error }: { error: MessageError }) {
  const { title, detail, hint } = describeError(error);
  return (
    <div className="query-error" role="alert">
      <p className="query-error-title">{title}</p>
      {detail && <p className="query-error-detail">{detail}</p>}
      {hint && <p className="query-error-hint">{hint}</p>}
    </div>
  );
}

interface ErrorCopy {
  title: string;
  detail?: string;
  hint?: string;
}

function describeError(error: MessageError): ErrorCopy {
  switch (error.code) {
    case "AI_ERROR":
      // 422 is the model saying the data can't answer the question; the message is its reason.
      return error.status === 422
        ? { title: "This question can't be answered from your data", detail: error.message }
        : { title: "The AI service didn't answer", detail: error.message };
    case "SQL_NOT_ALLOWED":
      return {
        title: "The generated query was blocked",
        detail: error.message,
        hint: "Only read-only queries can run. Try rephrasing the question.",
      };
    case "SQL_EXECUTION_ERROR":
      return error.message === "Query timed out"
        ? { title: "The query took too long", hint: "Try a narrower question." }
        : {
            title: "The generated query failed",
            detail: error.message,
            hint: "Try rephrasing the question.",
          };
    case "WORKSPACE_NOT_FOUND":
      return {
        title: "Your data is no longer on the server",
        hint: "Upload your files again to continue.",
      };
    case "CHAT_NOT_FOUND":
      return { title: "This chat was deleted", hint: "Ask again to start it over." };
    case "NETWORK_ERROR":
      return { title: "Can't reach the server", detail: error.message };
    case "INVALID_REQUEST":
      return { title: "Can't ask this question", detail: error.message };
    case "INTERNAL_ERROR":
      return { title: "The server hit an unexpected error", detail: error.message };
    default:
      // A 5xx without our error format: the backend crashed before it could answer properly.
      if (error.status >= 500) {
        return {
          title: "The server hit an unexpected error",
          detail: error.message,
          hint: "Details are in the terminal where the backend runs.",
        };
      }
      return { title: "Something went wrong", detail: error.message };
  }
}
