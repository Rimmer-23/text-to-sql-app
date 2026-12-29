import sqlite3
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors

from app.ai.base import AIProvider, GeneratedQuery, extract_sql, parse_answer
from app.ai.factory import _build_provider
from app.ai.gemini import GeminiProvider
from app.ai.prompts import PastQuestion, build_fix_prompt, build_system_prompt, build_user_prompt
from app.databases.base import Dialect, SchemaColumn, SchemaTable
from app.databases.sqlite import SQLITE
from app.errors import AppError, ErrorCode

SALES = SchemaTable(
    name="sales",
    row_count=2,
    columns=[
        SchemaColumn(name="city", original_name="City", type="TEXT"),
        SchemaColumn(name="amount", original_name="Amount (%)", type="INTEGER"),
    ],
    sample_rows=[["Praha", 100], ["Brno", 250]],
)


# --- answer cleanup ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        "SELECT 1",
        "  SELECT 1\n",
        "```sql\nSELECT 1\n```",
        "```\nSELECT 1\n```",
        "Here you go:\n```sql\nSELECT 1\n```\nHope this helps",
        "```sql\nSELECT 1",  # fence never closed
    ],
)
def test_extract_sql_strips_markdown(raw: str) -> None:
    assert extract_sql(raw) == "SELECT 1"


@pytest.mark.parametrize(
    "raw",
    [
        "SELECT 1\nEXPLANATION: Counts\n all orders.",
        "```sql\nSELECT 1\n```\nEXPLANATION: Counts all orders.",
        "```sql\nSELECT 1\nEXPLANATION: Counts all orders.\n```",
        "SELECT 1\n\n-- EXPLANATION: Counts all orders.",
    ],
)
def test_explanation_is_split_from_the_sql(raw: str) -> None:
    assert parse_answer(raw) == GeneratedQuery("SELECT 1", "Counts all orders.")


def test_explanation_is_optional() -> None:
    assert parse_answer("SELECT 1").explanation is None
    assert parse_answer("SELECT 1\nEXPLANATION:  ") == GeneratedQuery("SELECT 1", None)
    # Inside a value it is part of the query.
    sql = "SELECT 'EXPLANATION: x' AS note"
    assert parse_answer(sql) == GeneratedQuery(sql, None)


def test_refusal_wins_over_an_explanation() -> None:
    with pytest.raises(AppError) as exc_info:
        parse_answer("CANNOT_ANSWER: no weather data\nEXPLANATION: There is none.")
    assert exc_info.value.message == "no weather data"


def test_cannot_answer_becomes_readable_error() -> None:
    with pytest.raises(AppError) as exc_info:
        extract_sql("CANNOT_ANSWER: the data has no weather information")
    assert exc_info.value.code == ErrorCode.AI_ERROR
    assert exc_info.value.status_code == 422
    assert exc_info.value.message == "the data has no weather information"


@pytest.mark.parametrize("raw", ["", "   ", "```sql\n```"])
def test_empty_answer_is_an_error(raw: str) -> None:
    with pytest.raises(AppError) as exc_info:
        extract_sql(raw)
    assert exc_info.value.code == ErrorCode.AI_ERROR


# --- prompt -----------------------------------------------------------------------------


def test_prompt_contains_schema_original_names_and_question() -> None:
    prompt = build_user_prompt([SALES], "Top cities by amount")
    assert "\nsales, 2 rows:\n  city TEXT\n" in prompt  # "City" says nothing new
    assert '\n  amount INTEGER, original name "Amount (%)"\n' in prompt
    assert prompt.endswith("Question: Top cities by amount")


def test_prompt_includes_the_conversation_only_when_there_is_one() -> None:
    history = [PastQuestion("Sales by city", "SELECT 1"), PastQuestion("Only Brno", "SELECT 2")]
    prompt = build_user_prompt([SALES], "sort it", history)
    assert "Question: Sales by city\nSQL:\nSELECT 1\n" in prompt
    assert prompt.index("Sales by city") < prompt.index("Only Brno")
    assert prompt.endswith("Question: sort it")
    assert "SELECT 2" in build_fix_prompt([SALES], "sort it", "SELEC", "syntax", history)
    assert "conversation" not in build_user_prompt([SALES], "sort it")


def test_prompt_tells_about_dates_and_empty_cells() -> None:
    day = SchemaColumn("day", "Day", type="TEXT", date_format="YYYY-MM-DD", has_empty=True)
    orders = SchemaTable(name="orders", row_count=9, columns=[day], sample_rows=[])
    prompt = build_user_prompt([orders], "q")
    assert "\n  day TEXT, dates YYYY-MM-DD, some empty\n" in prompt
    assert "dates" not in build_user_prompt([SALES], "q")
    assert "empty" not in build_user_prompt([SALES], "q")


def test_system_prompt_describes_the_database_it_is_given() -> None:
    assert f"Database: SQLite {sqlite3.sqlite_version}\n" in build_system_prompt(SQLITE)
    other = Dialect("Other 1.0", "", hidden_prefixes=(), prompt_rules="- Its own rule.")
    prompt = build_system_prompt(other)
    assert "Database: Other 1.0\n" in prompt
    assert "\n- Its own rule.\n" in prompt
    assert "SQLite" not in prompt


def test_generate_sql_sends_system_and_user_prompt_and_cleans_answer() -> None:
    class Recorder(AIProvider):
        def complete(self, system_prompt: str, user_prompt: str) -> str:
            self.calls = (system_prompt, user_prompt)
            return "```sql\nSELECT * FROM sales\n```"

    provider = Recorder()
    assert provider.generate_sql(SQLITE, [SALES], "everything") == GeneratedQuery(
        "SELECT * FROM sales"
    )
    assert provider.calls[0] == build_system_prompt(SQLITE)
    assert "Question: everything" in provider.calls[1]


# --- provider selection -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "model", "key", "expected"),
    [
        ("openai", "m", "k", "Unknown AI_PROVIDER"),
        ("gemini", "m", "", "AI_API_KEY"),
        ("gemini", "", "k", "AI_MODEL"),
    ],
)
def test_misconfiguration_is_a_clear_error(name: str, model: str, key: str, expected: str) -> None:
    with pytest.raises(AppError) as exc_info:
        _build_provider(name, model, key, 30)
    assert exc_info.value.code == ErrorCode.AI_ERROR
    assert expected in exc_info.value.message


def test_builds_gemini_provider() -> None:
    assert isinstance(_build_provider("gemini", "some-model", "key", 30), GeminiProvider)


# --- Gemini, with the SDK client replaced by a fake ----------------------------------------


def _gemini_with(generate_content) -> GeminiProvider:
    provider = GeminiProvider(api_key="test-key", model="some-model", timeout_seconds=30)
    provider._client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    return provider


def test_gemini_passes_model_prompts_and_zero_temperature() -> None:
    calls = {}

    def generate_content(*, model, contents, config):
        calls.update(model=model, contents=contents, config=config)
        return SimpleNamespace(text="SELECT 1")

    assert _gemini_with(generate_content).complete("system", "user") == "SELECT 1"
    assert calls["model"] == "some-model"
    assert calls["contents"] == "user"
    assert calls["config"].system_instruction == "system"
    assert calls["config"].temperature == 0


def test_gemini_network_failure_becomes_ai_error() -> None:
    def generate_content(**_):
        raise ConnectionError("network down")

    with pytest.raises(AppError) as exc_info:
        _gemini_with(generate_content).complete("s", "u")
    assert exc_info.value.code == ErrorCode.AI_ERROR
    assert exc_info.value.status_code == 502
    assert "Could not reach the AI service (ConnectionError)" in exc_info.value.message


def _api_error(code: int, status: str, message: str) -> genai_errors.APIError:
    return genai_errors.APIError(
        code, {"error": {"code": code, "status": status, "message": message}}
    )


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (_api_error(503, "UNAVAILABLE", "high demand"), "overloaded right now"),
        (_api_error(429, "RESOURCE_EXHAUSTED", "quota"), "rate limit or quota"),
        (
            _api_error(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key."),
            "rejected the API key",
        ),
        (_api_error(403, "PERMISSION_DENIED", "denied"), "rejected the API key"),
        (_api_error(404, "NOT_FOUND", "models/x is not found"), "'some-model' was not found"),
        (_api_error(500, "INTERNAL", "oops"), "Gemini returned an error (500 INTERNAL): oops"),
    ],
)
def test_gemini_api_errors_are_explained(error: genai_errors.APIError, expected: str) -> None:
    def generate_content(**_):
        raise error

    with pytest.raises(AppError) as exc_info:
        _gemini_with(generate_content).complete("s", "u")
    assert exc_info.value.code == ErrorCode.AI_ERROR
    assert expected in exc_info.value.message


@pytest.mark.parametrize(("max_attempts", "expected"), [(2, 2), (1, 1), (0, 1)])
def test_gemini_retries_transient_errors(
    monkeypatch: pytest.MonkeyPatch, max_attempts: int, expected: int
) -> None:
    captured = {}
    monkeypatch.setattr(
        "app.ai.gemini.genai.Client", lambda **kwargs: captured.update(kwargs) or object()
    )
    GeminiProvider(api_key="k", model="m", timeout_seconds=30, max_attempts=max_attempts)

    options = captured["http_options"]
    assert options.timeout == 30_000
    assert options.retry_options.attempts == expected
    assert 503 in options.retry_options.http_status_codes
    assert 429 not in options.retry_options.http_status_codes  # quota errors don't heal in seconds


def test_gemini_empty_response_becomes_ai_error() -> None:
    with pytest.raises(AppError) as exc_info:
        _gemini_with(lambda **_: SimpleNamespace(text=None)).complete("s", "u")
    assert exc_info.value.code == ErrorCode.AI_ERROR
