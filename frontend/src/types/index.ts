// Mirrors backend/app/models/schemas.py. Keep the two in sync.

export interface WorkspaceCreated {
  workspace_id: string;
}

export interface ColumnInfo {
  name: string;
  original_name: string;
  type: string;
}

export interface UploadedTable {
  name: string;
  source_file: string;
  row_count: number;
  columns: ColumnInfo[];
}

export interface UploadResponse {
  tables: UploadedTable[];
}

export interface SampleDataResponse extends UploadResponse {
  topic: string;
}

export type CellValue = string | number | boolean | null;

export interface TableSchema {
  name: string;
  row_count: number;
  columns: ColumnInfo[];
  sample_rows: CellValue[][];
}

export interface SchemaResponse {
  workspace_id: string;
  tables: TableSchema[];
}

export interface QueryResponse {
  sql: string;
  columns: string[];
  rows: CellValue[][];
  row_count: number;
  truncated: boolean;
  /** What the query does, in the AI's words. Missing in older chats. */
  explanation?: string | null;
  /** Values the question asks about that the data doesn't have. Missing in older chats. */
  notes?: string[];
}

export type ErrorCode =
  | "INVALID_FILE"
  | "INVALID_REQUEST"
  | "SQL_NOT_ALLOWED"
  | "SQL_EXECUTION_ERROR"
  | "AI_ERROR"
  | "WORKSPACE_NOT_FOUND"
  | "TABLE_NOT_FOUND"
  | "CHAT_NOT_FOUND"
  | "INTERNAL_ERROR"
  // Client-side only: the request never got a well-formed answer from the backend.
  | "NETWORK_ERROR"
  | "UNKNOWN_ERROR";

export interface MessageError {
  code: ErrorCode;
  message: string;
  status: number;
  sql?: string | null;
}

export interface ChatMessage {
  id: number;
  question: string;
  created_at: string;
  // Exactly one of the two is set.
  result: QueryResponse | null;
  error: MessageError | null;
}

export interface ChatSummary {
  id: string;
  title: string;
  updated_at: string;
}

export interface ChatList {
  chats: ChatSummary[];
}

export interface ChatDetail extends ChatSummary {
  messages: ChatMessage[];
}

export interface ErrorResponse {
  // `sql` is set for SQL_NOT_ALLOWED and SQL_EXECUTION_ERROR from a question.
  error: { code: ErrorCode; message: string; sql?: string };
}
