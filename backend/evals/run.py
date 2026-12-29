"""Measure how often the app answers correctly, with the real model. From backend/:

python -m evals.run                 # all cases, about 3 minutes on the free tier
python -m evals.run --only nulls    # one category
python -m evals.run --min-accuracy 0.9   # exit code 1 below 90%

Questions go through `question_service`, like in the app, so a broken query gets its one fix.
Every AI request counts toward the quota of the key in .env.
"""

import argparse
import json
import sys
import tempfile
import time
from collections import Counter, defaultdict
from datetime import datetime
from itertools import permutations
from pathlib import Path
from typing import Any

from app.ai.base import AIProvider
from app.ai.factory import get_ai_provider
from app.config import get_settings
from app.databases.base import Database
from app.databases.sqlite import SQLiteDatabase
from app.errors import AppError, ErrorCode
from app.services import ingest_service, query_service, question_service, workspace_service
from evals.cases import CASES, Case

SAMPLE_DATA = Path(__file__).parents[2] / "sample-data"
SAMPLE_FILES = ("customers.csv", "orders.csv", "products.csv")
RESULTS_DIR = Path(__file__).parent / "results"


class ThrottledAI(AIProvider):
    """Passes requests on, spaced out to stay under the rate limit, and counts them."""

    def __init__(self, ai: AIProvider, min_interval: float) -> None:
        self._ai = ai
        self._min_interval = min_interval
        self._last_request = float("-inf")
        self.requests = 0
        self.busy_seconds = 0.0  # without the waiting, so it can be reported as latency

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        time.sleep(max(0.0, self._last_request + self._min_interval - time.monotonic()))
        self._last_request = started = time.monotonic()
        self.requests += 1
        try:
            return self._ai.complete(system_prompt, user_prompt)
        finally:
            self.busy_seconds += time.monotonic() - started


def load_sample_db(data_dir: Path) -> Database:
    db_path = workspace_service.get_db_path(data_dir, workspace_service.create_workspace(data_dir))
    files = [
        ingest_service.UploadedFile(filename=name, content=(SAMPLE_DATA / name).read_bytes())
        for name in SAMPLE_FILES
    ]
    ingest_service.ingest_files(db_path, files)
    return SQLiteDatabase(db_path)


def _same_value(left: Any, right: Any) -> bool:
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return abs(left - right) <= 0.01  # the model may ROUND(..., 2)
    return left == right


def _same_row(left: list[Any], right: list[Any]) -> bool:
    return all(_same_value(a, b) for a, b in zip(left, right, strict=True))


def _same_rows(gold: list[list[Any]], actual: list[list[Any]], ordered: bool) -> bool:
    if ordered:
        return all(_same_row(a, b) for a, b in zip(gold, actual, strict=True))
    remaining = list(actual)
    for gold_row in gold:
        match = next((i for i, row in enumerate(remaining) if _same_row(gold_row, row)), None)
        if match is None:
            return False
        del remaining[match]
    return True


def same_result(gold: list[list[Any]], actual: list[list[Any]], ordered: bool) -> bool:
    """Compare values, not SQL. Column names, column order and extra columns don't matter."""
    if len(gold) != len(actual):
        return False
    if not gold:
        return True
    if len(actual[0]) < len(gold[0]):
        return False
    return any(
        _same_rows(gold, [[row[index] for index in picked] for row in actual], ordered)
        for picked in permutations(range(len(actual[0])), len(gold[0]))
    )


def run_case(case: Case, ai: ThrottledAI, database: Database) -> dict[str, Any]:
    """One case → verdict. `provider_error` is not the model's mistake, so it isn't scored."""

    def query(sql: str) -> list[list[Any]]:
        return query_service.run_query(database, sql, max_rows=1000, timeout_seconds=5).rows

    sql, rows, explanation, detail = None, None, None, ""
    requests_before, busy_before = ai.requests, ai.busy_seconds
    try:
        result = question_service.answer_question(
            ai,
            database,
            database.get_schema(),
            case.question,
            history=case.history,
            max_rows=1000,
            timeout_seconds=5,
        )
        sql, rows, explanation = result.sql, result.rows, result.explanation
    except AppError as exc:
        sql, detail = exc.sql, exc.message
        if exc.code == ErrorCode.AI_ERROR:
            outcome = "refused" if exc.status_code == 422 else "provider_error"
        else:
            outcome = "blocked" if exc.code == ErrorCode.SQL_NOT_ALLOWED else "sql_error"
    else:
        if not case.gold:
            outcome = "should_have_refused"
        elif any(same_result(query(gold), rows, case.ordered) for gold in case.gold):
            outcome = "correct"
        else:
            outcome = "wrong_result"

    passed = outcome == "correct" if case.gold else outcome in ("refused", "blocked")
    return {
        "id": case.id,
        "category": case.category,
        "question": case.question,
        "passed": passed,
        "outcome": outcome,
        "sql": sql,
        "explanation": explanation,
        "rows": rows[:5] if rows is not None else None,
        "detail": detail,
        "needed_fix": ai.requests - requests_before > 1,
        "latency_s": round(ai.busy_seconds - busy_before, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="run one category")
    parser.add_argument("--delay", type=float, default=4.5, help="min. seconds between requests")
    parser.add_argument("--min-accuracy", type=float, default=0.0)
    args = parser.parse_args()

    settings = get_settings()
    # The default delay fits the Gemini free tier: 15 requests a minute.
    ai = ThrottledAI(get_ai_provider(settings), args.delay)
    cases = [case for case in CASES if args.only in (None, case.category)]
    if not cases:
        parser.error(f"no cases in category '{args.only}'")

    results = []
    with tempfile.TemporaryDirectory() as tmp:
        database = load_sample_db(Path(tmp))
        for case in cases:
            result = run_case(case, ai, database)
            results.append(result)
            print(
                f"{'PASS' if result['passed'] else 'FAIL'}  {case.id:<26} {result['outcome']}"
                f"{' (after a fix)' if result['needed_fix'] else ''}",
                flush=True,
            )
            if not result["passed"]:
                print(f"      {result['sql'] or result['detail']}")

    scored = [result for result in results if result["outcome"] != "provider_error"]
    accuracy = sum(result["passed"] for result in scored) / len(scored) if scored else 0.0
    by_category = defaultdict(list)
    for result in scored:
        by_category[result["category"]].append(result["passed"])

    print(f"\nModel: {settings.ai_model}")
    print(f"Accuracy: {accuracy:.0%} ({len(scored)} scored, {len(results) - len(scored)} skipped)")
    for category, passes in by_category.items():
        print(f"  {category:<10} {sum(passes)}/{len(passes)}")
    print(f"Needed a fix: {sum(result['needed_fix'] for result in results)}")
    answered = [result for result in results if result["rows"] is not None]
    explained = sum(result["explanation"] is not None for result in answered)
    print(f"Explained: {explained} of {len(answered)} answers")
    print("Outcomes:", dict(Counter(result["outcome"] for result in results)))

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    report = {"model": settings.ai_model, "accuracy": accuracy, "results": results}
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved: {out}")
    return 0 if scored and accuracy >= args.min_accuracy else 1


if __name__ == "__main__":
    sys.exit(main())
