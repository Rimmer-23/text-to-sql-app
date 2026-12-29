"""The eval harness itself, without a model: gold queries run, and scoring is right."""

from collections.abc import Iterator

import pytest

from app.ai.base import AIProvider
from app.databases.base import Database
from app.errors import AppError, ErrorCode
from app.services.query_service import run_query
from evals.cases import CASES, Case
from evals.run import ThrottledAI, load_sample_db, run_case, same_result

COUNT_ORDERS = Case("count", "simple", "How many orders?", ("SELECT COUNT(*) FROM orders",))
MUST_REFUSE = Case("weather", "refuse", "Weather?")


class ScriptedAI(AIProvider):
    def __init__(self, *answers: str | AppError) -> None:
        self._answers = iter(answers)

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        answer = next(self._answers)
        if isinstance(answer, AppError):
            raise answer
        return answer


@pytest.fixture(scope="module")
def store(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Database]:
    yield load_sample_db(tmp_path_factory.mktemp("evals"))


def test_case_ids_are_unique() -> None:
    assert len({case.id for case in CASES}) == len(CASES)


@pytest.mark.parametrize("case", [case for case in CASES if case.gold], ids=lambda case: case.id)
def test_gold_queries_run(case: Case, store: Database) -> None:
    for gold in case.gold:
        rows = run_query(store, gold, max_rows=1000, timeout_seconds=5).rows
        assert rows or case.id == "customers_without_orders"
        assert all(value is not None for row in rows for value in row)


@pytest.mark.parametrize(
    ("actual", "ordered", "expected"),
    [
        ([["a", 1.0], ["b", 2.0]], True, True),
        ([["b", 2.0], ["a", 1.0]], False, True),
        ([["b", 2.0], ["a", 1.0]], True, False),
        ([[1.004, "x", "a"], [2, "y", "b"]], True, True),  # rounding, extra and moved columns
        ([["a", 2.0], ["b", 1.0]], False, False),
        ([["a", 1.0]], False, False),
        ([["a", 1.0], ["a", 1.0]], False, False),
        ([["a"], ["b"]], False, False),
    ],
)
def test_same_result(actual: list, ordered: bool, expected: bool) -> None:
    assert same_result([["a", 1.0], ["b", 2.0]], actual, ordered) is expected


@pytest.mark.parametrize(
    ("case", "answers", "passed", "outcome", "needed_fix"),
    [
        (COUNT_ORDERS, ["SELECT COUNT(*) FROM orders"], True, "correct", False),
        (COUNT_ORDERS, ["SELECT 1"], False, "wrong_result", False),
        (COUNT_ORDERS, ["SELECT x FROM orders", "SELECT 300"], True, "correct", True),
        (COUNT_ORDERS, ["SELECT x FROM orders"] * 2, False, "sql_error", True),
        (COUNT_ORDERS, ["CANNOT_ANSWER: no"], False, "refused", False),
        (COUNT_ORDERS, [AppError(ErrorCode.AI_ERROR, "x", 502)], False, "provider_error", False),
        (MUST_REFUSE, ["CANNOT_ANSWER: no"], True, "refused", False),
        (MUST_REFUSE, ["DROP TABLE orders"], True, "blocked", False),
        (MUST_REFUSE, ["SELECT 1"], False, "should_have_refused", False),
    ],
)
def test_run_case(
    store: Database, case: Case, answers: list, passed: bool, outcome: str, needed_fix: bool
) -> None:
    result = run_case(case, ThrottledAI(ScriptedAI(*answers), min_interval=0), store)
    assert (result["passed"], result["outcome"], result["needed_fix"]) == (
        passed,
        outcome,
        needed_fix,
    )
