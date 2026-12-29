# Text-to-SQL

Ask questions about your CSV and Excel files in plain English. An LLM writes the SQL, a guard checks it,
SQLite runs it read-only, and the answer comes back as a table with a short explanation.

![Revenue by product category: an explanation of what was counted, a table and a bar chart](docs/screenshot.png)

- **Upload several CSV and Excel files at once.** Each file or Excel sheet becomes a table, so
  questions can join them.
- **No files at hand?** "Create sample data" invents two or three related tables on a random,
  unusual topic, a new one every time.
- **Ask in plain English**, for example "Which 3 cities' customers spent the most on delivered orders?"
- **Ask follow-ups.** "Only for 2025" or "sort it by name" refine the previous answer.
- **Come back later.** Chats are saved; reopen any of them with all its answers.
- **Know what was counted.** Each answer says in a sentence or two what it shows and what it leaves
  out, such as cancelled orders.
- **See a chart when you want one.** "Show chart" draws bars, or a line for change over time.
- **See the SQL behind the answer.** The query is one click away, for trust and debugging.
- **Take the answer with you.** Download any result as CSV.
- **Get a clear reason when something fails:** the data can't answer the question, the generated
  query was blocked or broke, the AI service is overloaded.

## How it works

Question → Gemini writes SQL → `sql_guard` checks it → SQLite runs it read-only → table.

1. On upload, each CSV or Excel sheet is parsed with pandas (delimiter and types detected, titles
   above an Excel table skipped, column names normalized to `snake_case`) and stored as a table in
   the workspace's own SQLite file.
2. For a question, the backend sends the model the **schema only**: names of tables and columns
   with the original headers, types, row counts, and the format of date columns. Nothing from
   inside the tables is sent, and query results never go back to the model. In a chat it also gets
   the last five answered questions with their SQL, so it can understand a follow-up.
3. The SQL that comes back is treated as untrusted input (see below), executed, and returned with
   its column names so any result renders in the same generic table.
4. If the query turns out broken (a syntax error, an unknown column), the model gets the query and
   the error message back and has one chance to fix it. The new query passes the same checks.
   Blocked queries are never sent back. An error that only appears while the query runs can quote
   a value from a table, so the model is told that it failed, but not the message.
5. The explanation comes from the model in the same reply as the SQL. It describes the query, not
   the result, which the model never sees.
6. Questions, answers and errors are saved to the chat, in a separate `chats.db` next to the data.

**Sample data** costs one request of about 600 tokens. The model gets two random ideas ("a castle;
noise complaints") and returns only a recipe: columns, lists of values and ranges. The backend
makes the rows from it, 200 to 500 in total. The next sample replaces the previous one; uploaded
files are never touched.

## Safety: the SQL comes from a model

Prompt instructions are not a security boundary, so the SQL is checked and contained in code,
in independent layers:

| Layer | What it does |
|---|---|
| Parse with sqlglot | Exactly one statement, and it must be a query (`SELECT`, `WITH`, `UNION`). `INSERT`, `UPDATE`, `DELETE`, `DROP`, `CREATE`, `ALTER`, `ATTACH`, `PRAGMA` and the rest are rejected, also when nested or appended after a `;`. |
| Hidden tables | Internal tables (`_columns_meta`, `sqlite_master`) and `pragma_*` table functions can't be queried, so the schema behind the app stays private. |
| Separate chat file | Chats are in their own SQLite file, which the connection for generated SQL never opens. |
| Read-only connection | Queries run on `mode=ro` with attached databases disabled, so even a guard bug can't write. |
| Row limit | Every query gets a `LIMIT` (1,000 rows by default); the app fetches one extra row to tell the user when the result was cut off. |
| Timeout | A SQLite progress handler stops long-running queries (5 s by default). |
| Value size cap | A single value is capped at 10 MB, so a function like `randomblob(900000000)` fails at once instead of eating memory. |

The test suite includes these attacks: `DROP` smuggled after a `SELECT`, `ATTACH`, `PRAGMA`,
service tables in subqueries, `LIMIT -1`, oversized values and runaway recursive queries.

## Tech stack

| | |
|---|---|
| Backend | Python 3.11+, FastAPI, Pydantic v2, pandas, sqlglot, SQLite |
| AI | Google Gemini via the `google-genai` SDK, behind a small provider interface |
| Frontend | React 19, TypeScript, Vite, Motion |
| Quality | pytest, ruff, black; Vitest, Testing Library, ESLint, Prettier |

## Getting started

You need Python 3.11+, Node.js 22.22+ (or 24.15+) and a free Gemini API key.

### 1. Backend

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows; on Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # then put your API key in .env, see step 2
uvicorn app.main:app --reload --port 8000
```

Run `uvicorn` from `backend/`: that is where it looks for `.env`. Restart it after editing `.env`.
Interactive API docs are at http://localhost:8000/docs.

### 2. Gemini API key

Create a key in [Google AI Studio](https://aistudio.google.com) (Get API key → Create API key)
and put it in `backend/.env`:

```
AI_PROVIDER=gemini
AI_MODEL=gemini-3.5-flash-lite
AI_API_KEY=your-key
```

`gemini-3.5-flash-lite` is the recommended model: it is fast, answers the sample questions
(joins included) correctly, and its free tier allows 15 requests a minute and 500 a day.
Larger models can have much smaller free limits (Gemini 3.8 Flash: 5 a minute, 20 a day).
Your project's current limits are on the [Rate Limit](https://aistudio.google.com/rate-limit)
page in AI Studio; daily limits reset at midnight Pacific time.

`.env` holds your key and is ignored by git. Never commit it.

### 3. Frontend

In a second terminal:

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173, /api is proxied to :8000
```

### 4. Try it

[`sample-data/`](sample-data/) is a small coffee-equipment store: `customers`, `orders` and
`products` as related CSV files, plus 12 questions with known answers, from simple counts to
three-table joins with missing discounts, an unanswerable question and a delete attempt.
Upload all three files at once and compare the app's answers with the table in its README.

## Configuration

All settings come from `backend/.env` (see [`.env.example`](backend/.env.example)):

| Variable | Default | Meaning |
|---|---|---|
| `AI_PROVIDER` | `gemini` | AI provider |
| `AI_MODEL` | `gemini-3.5-flash-lite` | Model name; never hard-coded |
| `AI_API_KEY` | — | Provider API key |
| `AI_TIMEOUT_SECONDS` | `30` | Timeout for one AI request |
| `AI_MAX_ATTEMPTS` | `2` | Attempts per AI request when the model is overloaded (5xx); `1` disables retries. Failed requests count toward the quota. |
| `DATA_DIR` | `./data` | Where workspace databases are stored |
| `MAX_UPLOAD_MB` | `50` | Maximum size of one uploaded file |
| `MAX_RESULT_ROWS` | `1000` | Maximum rows returned for one question |
| `QUERY_TIMEOUT_SECONDS` | `5` | Maximum run time of one SQL query |
| `CORS_ORIGINS` | `http://localhost:5173` | Allowed browser origins, comma-separated |

## API

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/workspaces` | Create a workspace → `{ workspace_id }` |
| `POST` | `/api/workspaces/{id}/files` | Upload one or more `.csv`, `.xlsx` or `.xls` files (multipart, field `files`) |
| `POST` | `/api/workspaces/{id}/sample-data` | Invent sample tables → `{ topic, tables }`; replaces the previous sample |
| `GET` | `/api/workspaces/{id}/schema` | Tables with columns, types, row counts and sample rows |
| `DELETE` | `/api/workspaces/{id}/tables/{table}` | Remove a table |
| `GET` | `/api/workspaces/{id}/chats` | Chats, most recent first: `{ chats: [{ id, title, updated_at }] }` |
| `GET` | `/api/workspaces/{id}/chats/{chat}` | One chat with its `messages` |
| `POST` | `/api/workspaces/{id}/chats/{chat}/messages` | `{ question }` → `{ id, question, created_at, result, error }`. The client picks the chat's UUID; its first message creates the chat. |
| `DELETE` | `/api/workspaces/{id}/chats/{chat}` | Delete a chat |
| `POST` | `/api/workspaces/{id}/query` | One question without a chat: `{ question }` → `{ sql, columns, rows, row_count, truncated, explanation }`. `explanation` can be `null`. |

A message's `result` has the same shape as the answer of `/query`.

Errors share one format: `{ "error": { "code": "...", "message": "..." } }`, with codes such as
`INVALID_FILE`, `SQL_NOT_ALLOWED`, `SQL_EXECUTION_ERROR`, `AI_ERROR`,
`WORKSPACE_NOT_FOUND` and `CHAT_NOT_FOUND`.
When the generated SQL was blocked or failed, the error also carries that `sql`.

## Project structure

```
backend/
  app/
    api/          # thin FastAPI routers
    ai/           # provider interface, prompt, Gemini provider
    databases/    # database interface and SQLite: schema, safe execution, dialect
    services/     # ingest, sample data, sql_guard, questions, chats
    models/       # Pydantic request and response models
  evals/          # accuracy check against the real model
  tests/
frontend/
  src/
    api/          # typed API client
    hooks/        # workspace, chats and upload state
    components/   # sidebar, chat, question box, results, charts, SQL preview
sample-data/      # demo CSV files with questions and expected answers
```

## Development

```bash
# backend/
pytest
ruff check . && black --check .

# frontend/
npm test
npm run lint && npm run format:check && npm run build
```

Backend tests use a fake AI provider and ignore `.env`, so they never call a real model.
GitHub Actions runs all of these checks on every pull request and push to `main`
([`ci.yml`](.github/workflows/ci.yml)).

## Accuracy

Tests can't tell whether the model understands a question, so a separate script asks it 45
questions about the sample data and scores the answers:

```bash
# backend/, with an API key in .env
python -m evals.run                   # about 4 minutes and 45 requests of your quota
python -m evals.run --only wording    # one category
```

It compares query **results** with those of hand-written SQL, not the SQL text, because the same
answer can be computed in many ways. The questions cover joins, missing values, dates, shares,
rankings, typos, vague wording and follow-ups in a chat, plus questions the app must refuse and attempts to change data.

`gemini-3.5-flash-lite` got 41 of 45 right on 2026-12-29. The same day it got 44 with the previous
prompt, which also contained sample rows and lists of values: not sending any data has a price.
Each number is a single run, and scores can shift by a question or two between runs. The four
misses come from things the model can no longer see:

- Orders without a discount have an empty cell there, not 0. That broke "How many orders had no
  discount?" and the share of revenue per category.
- "how many ordrs got canceled": the data spells it "Cancelled".
- "How many customers have ordered both a grinder and coffee beans?": it searched the product names,
  although "Grinders" and "Beans" are categories.

Run it after changing the prompt or the model. The cases are in [`backend/evals/cases.py`](backend/evals/cases.py).

## Limitations

- **No authentication.** A workspace is identified only by a random ID stored in the browser.
  This is built for running locally, not for exposing to the internet.
- **One table per Excel sheet.** Several tables side by side on one sheet are read as one.
  Password-protected files can't be opened.
- **One AI provider.** The provider interface is ready for others; OpenAI is planned.
- **English data and questions.** CSV files must be UTF-8.
- **The model doesn't see your values.** It guesses how they are spelled from the question. If the
  data says "CZ" and you ask about "Czechia", the answer can come out empty; use the word from
  the data.
- **Small to medium data.** SQLite is plenty for files up to the upload limit; larger data
  would call for DuckDB or PostgreSQL.
- **Model mistakes are possible.** The explanation can be wrong too; the SQL is always
  there so an answer can be checked.

## License

[MIT](LICENSE)
