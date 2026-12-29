"""The eval harness itself, without a model: gold queries run, and scoring is right."""

from pathlib import Path

import pytest

from app.ai.base import AIProvider
from app.databases.base import Database
from app.errors import AppError, ErrorCode
from app.services.query_service import run_query
from evals.cases import Case
from evals.run import ALL_CASES, ThrottledAI, load_db, run_case, same_result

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
def databases(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Database]:
    folder = tmp_path_factory.mktemp("evals")
    return {name: load_db(name, folder) for name in ALL_CASES}


@pytest.fixture
def store(databases: dict[str, Database]) -> Database:
    return databases["coffee"]


def test_case_ids_are_unique() -> None:
    ids = [case.id for cases in ALL_CASES.values() for case in cases]
    assert len(set(ids)) == len(ids)


@pytest.mark.parametrize("name", ALL_CASES)
def test_gold_queries_run(name: str, databases: dict[str, Database]) -> None:
    for case in ALL_CASES[name]:
        for gold in case.gold:
            result = run_query(databases[name], gold, max_rows=1000, timeout_seconds=5)
            assert result.rows or case.id == "customers_without_orders", case.id
            assert all(value is not None for row in result.rows for value in row), case.id


def test_generated_data_depends_only_on_the_seed(tmp_path: Path) -> None:
    first, again, other = (load_db("clinic", tmp_path, seed).get_schema() for seed in (1, 1, 2))
    assert first == again
    assert first != other


def test_cached_answers_are_not_requested_again(store: Database) -> None:
    ai = ThrottledAI(ScriptedAI("SELECT COUNT(*) FROM orders"), min_interval=0, cache={})
    assert run_case(COUNT_ORDERS, ai, store)["passed"]
    assert run_case(COUNT_ORDERS, ai, store)["passed"]
    assert ai.sent == 1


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
