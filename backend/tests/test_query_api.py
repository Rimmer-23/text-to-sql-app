from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.ai.base import AIProvider
from app.ai.factory import get_ai_provider
from app.config import get_settings
from app.errors import AppError, ErrorCode
from app.main import app


class FakeAI(AIProvider):
    """Returns a canned answer and records what it was asked."""

    def __init__(self) -> None:
        self.answer = "SELECT 1"
        self.fix: str | AppError | None = None  # answer to a request to fix SQL, if different
        self.match: str | AppError | None = None  # the same for a value that was not found
        self.prompts: list[str] = []
        self.system_prompts: list[str] = []

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.prompts.append(user_prompt)
        self.system_prompts.append(system_prompt)
        answer: str | AppError | None = None
        if "Your previous query failed" in user_prompt:
            answer = self.fix
        elif "no row at all meets" in user_prompt:
            answer = self.match
        if isinstance(answer, AppError):
            raise answer
        return self.answer if answer is None else answer


@pytest.fixture
def fake_ai(client: TestClient) -> Iterator[FakeAI]:
    fake = FakeAI()
    app.dependency_overrides[get_ai_provider] = lambda: fake
    yield fake


def workspace_with_sales(client: TestClient) -> str:
    workspace_id = client.post("/api/workspaces").json()["workspace_id"]
    csv = b"City,Amount ($)\nPrague,100\nBrno,250\nPrague,80\n"
    response = client.post(
        f"/api/workspaces/{workspace_id}/files", files=[("files", ("sales.csv", csv, "text/csv"))]
    )
    assert response.status_code == 200
    return workspace_id


def ask(client: TestClient, workspace_id: str, question: str):
    return client.post(f"/api/workspaces/{workspace_id}/query", json={"question": question})


def test_question_to_result(client: TestClient, fake_ai: FakeAI) -> None:
    workspace_id = workspace_with_sales(client)
    fake_ai.answer = (
        "```sql\nSELECT city, SUM(amount) AS total FROM sales GROUP BY city "
        "ORDER BY total DESC\n```"
    )

    response = ask(client, workspace_id, "  Total amount by city  ")

    assert response.status_code == 200
    body = response.json()
    assert body["columns"] == ["city", "total"]
    assert body["rows"] == [["Brno", 250], ["Prague", 180]]
    assert body["row_count"] == 2
    assert body["truncated"] is False
    assert body["sql"].endswith("LIMIT 1000")  # the real limit, not the internal +1 probe
    assert body["sql"].startswith("SELECT\n")  # laid out on lines for reading

    prompt = fake_ai.prompts[0]
    assert "\n  city TEXT\n" in prompt
    assert 'original name "Amount ($)"' in prompt
    assert prompt.endswith("Question: Total amount by city")  # trimmed


def test_dangerous_sql_from_ai_is_blocked(client: TestClient, fake_ai: FakeAI) -> None:
    workspace_id = workspace_with_sales(client)
    fake_ai.answer = "DROP TABLE sales"

    response = ask(client, workspace_id, "delete everything")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "SQL_NOT_ALLOWED"
    assert response.json()["error"]["sql"] == "DROP TABLE sales"
    assert len(fake_ai.prompts) == 1  # blocked queries are not sent back for a fix

    fake_ai.answer = "SELECT COUNT(*) AS n FROM sales"
    assert ask(client, workspace_id, "how many rows").json()["rows"] == [[3]]


def test_cannot_answer(client: TestClient, fake_ai: FakeAI) -> None:
    workspace_id = workspace_with_sales(client)
    fake_ai.answer = "CANNOT_ANSWER: no weather data"

    response = ask(client, workspace_id, "what is the weather")
    assert response.status_code == 422
    assert response.json()["error"] == {"code": "AI_ERROR", "message": "no weather data"}


def test_broken_sql_from_ai(client: TestClient, fake_ai: FakeAI) -> None:
    workspace_id = workspace_with_sales(client)
    fake_ai.answer = "SELECT no_such_column FROM sales"

    response = ask(client, workspace_id, "?")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "SQL_EXECUTION_ERROR"
    assert response.json()["error"]["sql"] == "SELECT no_such_column FROM sales"
    assert len(fake_ai.prompts) == 2  # one attempt to fix it, then give up


@pytest.mark.parametrize(
    ("broken", "error"),
    [
        ("SELECT town FROM sales", "no such column: town"),
        ("SELECT city FROM (sales", "Could not parse SQL"),
    ],
)
def test_broken_sql_is_fixed_by_the_ai(
    client: TestClient, fake_ai: FakeAI, broken: str, error: str
) -> None:
    workspace_id = workspace_with_sales(client)
    fake_ai.answer = broken
    fake_ai.fix = "SELECT COUNT(DISTINCT city) AS n FROM sales"

    response = ask(client, workspace_id, "how many cities")

    assert response.status_code == 200
    assert response.json()["rows"] == [[2]]
    assert "COUNT(DISTINCT city)" in response.json()["sql"]  # the query that actually ran
    first, second = fake_ai.prompts
    assert second.startswith(first)  # same schema and question
    assert broken in second
    assert error in second


def test_no_value_from_the_tables_reaches_the_ai(client: TestClient, fake_ai: FakeAI) -> None:
    workspace_id = client.post("/api/workspaces").json()["workspace_id"]
    csv = (
        "Town,Status,Price,Sold on\n"
        "Zlatohrad,Shipped,48151.62,2019-03-07\n"
        "Zlatohrad,Shipped,48151.62,2019-03-07\n"
        "Modrany,Lost,34277.99,2018-11-23\n"
    )
    client.post(
        f"/api/workspaces/{workspace_id}/files",
        files=[("files", ("sales.csv", csv.encode(), "text/csv"))],
    )
    chat = f"/api/workspaces/{workspace_id}/chats/{uuid4()}/messages"

    fake_ai.answer = "SELECT * FROM sales"
    assert "Zlatohrad" in client.post(chat, json={"question": "all"}).text  # the user sees them
    fake_ai.answer = "SELECT nope FROM sales"  # fails before it reads any data
    client.post(chat, json={"question": "broken"})
    fake_ai.answer = "SELECT price FROM sales WHERE status IN ('shipped', 'sent')"
    aligned = client.post(chat, json={"question": "sent ones"}).json()["result"]
    assert "'Shipped'" in aligned["sql"]  # as stored; only the user gets this version
    fake_ai.answer = "SELECT price FROM sales WHERE town = 'Atlantis'"
    notes = client.post(chat, json={"question": "atlantis"}).json()["result"]["notes"]
    assert notes == ['No row has "Atlantis" in town. It has: Modrany, Zlatohrad.']
    fake_ai.answer = "SELECT json_extract('{}', town) FROM sales"  # the error quotes a value
    error = client.post(chat, json={"question": "worse"}).json()["error"]
    assert "Zlatohrad" in error["message"]

    assert len(fake_ai.prompts) == 8  # five questions; three queries went back
    assert "no such column: nope" in fake_ai.prompts[2]
    assert "no row at all meets these conditions:\n- town = 'Atlantis'" in fake_ai.prompts[5]
    assert "status IN ('shipped', 'sent')" in fake_ai.prompts[6]  # history, as the AI wrote it
    assert "fails on some stored values" in fake_ai.prompts[7]
    sent = "\n".join(fake_ai.prompts + fake_ai.system_prompts)
    assert "sold_on TEXT, dates YYYY-MM-DD" in sent
    for value in ("Zlatohrad", "Modrany", "Shipped", "Lost", "48151", "34277", "2019", "2018"):
        assert value not in sent


@pytest.mark.parametrize(
    ("sql", "rows"),
    [
        ('SELECT SUM("Amount ($)") AS total FROM sales', [[430]]),
        ('SELECT s."Amount ($)" AS a FROM sales AS s WHERE s."amount ($)" > 200', [[250]]),
        # The name of a result column stays what it is.
        (
            'SELECT city, -SUM(amount) AS "Amount ($)" FROM sales GROUP BY city '
            'ORDER BY "Amount ($)"',
            [["Brno", -250], ["Prague", -180]],
        ),
    ],
)
def test_headers_of_the_file_work_as_column_names(
    client: TestClient, fake_ai: FakeAI, sql: str, rows: list
) -> None:
    workspace_id = workspace_with_sales(client)
    fake_ai.answer = sql
    assert ask(client, workspace_id, "?").json()["rows"] == rows
    assert len(fake_ai.prompts) == 1


def test_a_value_that_is_not_found_gets_a_second_query(client: TestClient, fake_ai: FakeAI) -> None:
    workspace_id = workspace_with_sales(client)
    fake_ai.answer = "SELECT COUNT(*) AS n FROM sales WHERE city = 'Praha'"
    fake_ai.match = "SELECT COUNT(*) AS n FROM sales WHERE city IN ('Praha', 'Prague')"

    body = ask(client, workspace_id, "how many in Praha").json()

    assert body["rows"] == [[2]]
    assert body["notes"] == []
    assert len(fake_ai.prompts) == 2


@pytest.mark.parametrize(
    "second",
    [
        "SELECT COUNT(*) AS n FROM sales WHERE city = 'Praha'",
        "SELECT COUNT(*) AS n FROM sales WHERE city = 'Praga'",
        "SELECT nope FROM sales",
        "DROP TABLE sales",
        "CANNOT_ANSWER: no such city",
        AppError(ErrorCode.AI_ERROR, "quota reached", 502),
    ],
)
def test_a_second_query_that_is_no_better_is_ignored(
    client: TestClient, fake_ai: FakeAI, second: str | AppError
) -> None:
    workspace_id = workspace_with_sales(client)
    fake_ai.answer = "SELECT COUNT(*) AS n FROM sales WHERE city = 'Praha'"
    fake_ai.match = second

    body = ask(client, workspace_id, "how many in Praha").json()

    assert body["rows"] == [[0]]
    assert "'Praha'" in body["sql"]
    assert body["notes"] == ['No row has "Praha" in city. It has: Brno, Prague.']
    assert len(fake_ai.prompts) == 2


def test_fixed_sql_is_guarded_too(client: TestClient, fake_ai: FakeAI) -> None:
    workspace_id = workspace_with_sales(client)
    fake_ai.answer = "SELECT town FROM sales"
    fake_ai.fix = "DROP TABLE sales"

    error = ask(client, workspace_id, "?").json()["error"]
    assert error["code"] == "SQL_NOT_ALLOWED"
    assert error["sql"] == "DROP TABLE sales"


def test_ai_failure_during_fix_keeps_the_sql_error(client: TestClient, fake_ai: FakeAI) -> None:
    workspace_id = workspace_with_sales(client)
    fake_ai.answer = "SELECT town FROM sales"
    fake_ai.fix = AppError(ErrorCode.AI_ERROR, "quota reached", 502)

    error = ask(client, workspace_id, "?").json()["error"]
    assert error["code"] == "SQL_EXECUTION_ERROR"
    assert error["message"] == "no such column: town"
    assert error["sql"] == "SELECT town FROM sales"


def test_ai_can_give_up_during_fix(client: TestClient, fake_ai: FakeAI) -> None:
    workspace_id = workspace_with_sales(client)
    fake_ai.answer = "SELECT town FROM sales"
    fake_ai.fix = "CANNOT_ANSWER: there are no towns"

    response = ask(client, workspace_id, "?")
    assert response.status_code == 422
    assert response.json()["error"] == {"code": "AI_ERROR", "message": "there are no towns"}


def test_timed_out_query_is_not_retried(client: TestClient, fake_ai: FakeAI, settings) -> None:
    workspace_id = workspace_with_sales(client)
    settings.query_timeout_seconds = 0.05
    fake_ai.answer = (
        "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT COUNT(*) FROM n"
    )

    error = ask(client, workspace_id, "?").json()["error"]
    assert error["message"] == "Query timed out"
    assert len(fake_ai.prompts) == 1


def test_workspace_without_tables(client: TestClient, fake_ai: FakeAI) -> None:
    workspace_id = client.post("/api/workspaces").json()["workspace_id"]
    response = ask(client, workspace_id, "anything")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
    assert fake_ai.prompts == []  # no AI call wasted


def test_unknown_workspace(client: TestClient, fake_ai: FakeAI) -> None:
    response = ask(client, "00000000-0000-0000-0000-000000000000", "q")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"
    assert "sql" not in response.json()["error"]  # only errors about generated SQL carry it


@pytest.mark.parametrize(
    "body", [{"question": ""}, {"question": "   "}, {}, {"question": "x" * 2001}]
)
def test_invalid_question(client: TestClient, fake_ai: FakeAI, body: dict) -> None:
    workspace_id = workspace_with_sales(client)
    response = client.post(f"/api/workspaces/{workspace_id}/query", json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_ai_not_configured(client: TestClient) -> None:
    # No fake: the real factory runs with the test settings, which have no API key.
    workspace_id = workspace_with_sales(client)
    response = ask(client, workspace_id, "q")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "AI_ERROR"
    assert "AI_API_KEY" in response.json()["error"]["message"]


def test_missing_gemini_sdk_is_explained(client: TestClient, settings, monkeypatch) -> None:
    import sys

    from app.ai.factory import _build_provider

    _build_provider.cache_clear()
    monkeypatch.setitem(sys.modules, "app.ai.gemini", None)  # makes the import fail
    settings.ai_api_key, settings.ai_model = "key", "some-model"
    workspace_id = workspace_with_sales(client)

    response = ask(client, workspace_id, "q")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "AI_ERROR"
    assert "pip install -r requirements.txt" in response.json()["error"]["message"]
    _build_provider.cache_clear()


def test_unexpected_errors_keep_the_error_format(settings) -> None:
    class BrokenAI(AIProvider):
        def complete(self, system_prompt: str, user_prompt: str) -> str:
            raise RuntimeError("boom")

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_ai_provider] = BrokenAI
    try:
        # raise_server_exceptions=False: see the response a browser gets, not the re-raise.
        with TestClient(app, raise_server_exceptions=False) as client:
            workspace_id = workspace_with_sales(client)
            response = ask(client, workspace_id, "q")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "INTERNAL_ERROR"
    assert "RuntimeError" in error["message"]
    assert "boom" not in error["message"]  # internals stay in the server log
