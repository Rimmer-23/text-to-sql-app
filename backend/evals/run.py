"""Measure how often the app answers correctly, with the real model. From backend/:

python -m evals.run                       # all cases, about 12 minutes on the free tier
python -m evals.run --data clinic bank    # some of the data sets; "coffee" is sample-data/
python -m evals.run --only nulls          # one category
python -m evals.run --min-accuracy 0.9    # exit code 1 below 90%

Questions go through `question_service`, like in the app, so a broken query gets its one fix.
Every AI request counts toward the quota of the key in .env. Answers are cached, so a request
that didn't change since an earlier run is free; `--fresh` asks again.

The control data sets are there to notice a prompt that is tuned to the other questions. Only
their totals are printed: a prompt improved by reading their failures would no longer be tested.
"""

import argparse
import hashlib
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
from evals.datasets import make_csv_files
from evals.random_cases import RANDOM_CASES

SAMPLE_DATA = Path(__file__).parents[2] / "sample-data"
SAMPLE_FILES = ("customers.csv", "orders.csv", "products.csv")
RESULTS_DIR = Path(__file__).parent / "results"
CACHE_FILE = RESULTS_DIR / "cache.json"

ALL_CASES: dict[str, list[Case]] = {"coffee": CASES, **RANDOM_CASES}
CONTROL = ("logistics", "real_estate", "bank")
DEFAULT_SEED = 2  # no ties for a first place, so every question has one answer
# In a row. The daily quota is used up, or the service is down: the rest would fail as well.
MAX_PROVIDER_ERRORS = 3


class ThrottledAI(AIProvider):
    """Passes requests on, spaced out to stay under the rate limit, and counts them.

    With a cache, only new requests are passed on. That is fair at temperature 0, and makes
    trying a change cost no more of the quota than what the change affects.
    """

    def __init__(
        self,
        ai: AIProvider,
        min_interval: float,
        cache: dict[str, Any] | None = None,
        tag: str = "",
    ) -> None:
        self._ai = ai
        self._min_interval = min_interval
        self._last_request = float("-inf")
        self._cache = cache
        self._tag = tag  # what else the answer depends on: the model
        self.answers: list[str] = []
        self.sent = 0  # requests that were not in the cache
        self.busy_seconds = 0.0  # without the waiting, so it can be reported as latency
        self.tokens_in = self.tokens_out = 0

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        key = hashlib.sha256(f"{self._tag}\0{system_prompt}\0{user_prompt}".encode()).hexdigest()
        entry = (self._cache or {}).get(key)
        if entry is None:
            entry = self._send(system_prompt, user_prompt)
            if self._cache is not None:
                self._cache[key] = entry
        self.busy_seconds += entry["seconds"]
        self.tokens_in += entry["tokens"][0]
        self.tokens_out += entry["tokens"][1]
        self.answers.append(entry["answer"])
        return entry["answer"]

    def _send(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        time.sleep(max(0.0, self._last_request + self._min_interval - time.monotonic()))
        self._last_request = started = time.monotonic()
        self.sent += 1
        answer = self._ai.complete(system_prompt, user_prompt)
        return {
            "answer": answer,
            "tokens": self._ai.last_tokens,
            "seconds": time.monotonic() - started,
        }


class _Recorded(AIProvider):
    """Gives one recorded answer and is then unavailable, to see how far that answer gets."""

    def __init__(self, answer: str) -> None:
        self._answers = [answer]

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        if not self._answers:
            raise AppError(ErrorCode.AI_ERROR, "no more answers", 502)
        return self._answers.pop()


def load_db(name: str, data_dir: Path, seed: int = DEFAULT_SEED) -> Database:
    db_path = workspace_service.get_db_path(data_dir, workspace_service.create_workspace(data_dir))
    if name == "coffee":
        contents = {file: (SAMPLE_DATA / file).read_bytes() for file in SAMPLE_FILES}
    else:
        contents = make_csv_files(name, seed)
    files = [ingest_service.UploadedFile(file, content) for file, content in contents.items()]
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

    def is_correct(rows: list[list[Any]]) -> bool:
        return any(same_result(query(gold), rows, case.ordered) for gold in case.gold)

    sql, rows, explanation, detail = None, None, None, ""
    ai.answers.clear()
    busy_before = ai.busy_seconds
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
        else:
            outcome = "correct" if is_correct(rows) else "wrong_result"

    passed = outcome == "correct" if case.gold else outcome in ("refused", "blocked")
    needed_fix = len(ai.answers) > 1
    first_try = passed
    if needed_fix and case.gold:
        only_first = ThrottledAI(_Recorded(ai.answers[0]), min_interval=0)
        first_try = run_case(case, only_first, database)["passed"]
    return {
        "id": case.id,
        "category": case.category,
        "question": case.question,
        "passed": passed,
        "first_try": first_try,
        "outcome": outcome,
        "sql": sql,
        "explanation": explanation,
        "rows": rows[:5] if rows is not None else None,
        "detail": detail,
        "answers": list(ai.answers),
        "needed_fix": needed_fix,
        "latency_s": round(ai.busy_seconds - busy_before, 2),
    }


def _score(results: list[dict[str, Any]], key: str = "passed") -> str:
    return f"{sum(result[key] for result in results)}/{len(results)}"


def _load_cache(fresh: bool) -> dict[str, Any]:
    if fresh or not CACHE_FILE.exists():
        return {}
    return json.loads(CACHE_FILE.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", nargs="+", choices=ALL_CASES, default=list(ALL_CASES))
    parser.add_argument("--only", help="run one category")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="of the generated data")
    parser.add_argument("--fresh", action="store_true", help="ignore cached answers")
    parser.add_argument("--delay", type=float, default=4.2, help="min. seconds between requests")
    parser.add_argument("--min-accuracy", type=float, default=0.0)
    args = parser.parse_args()

    settings = get_settings()
    RESULTS_DIR.mkdir(exist_ok=True)
    cache = _load_cache(args.fresh)
    # The default delay fits the Gemini free tier: 15 requests a minute.
    ai = ThrottledAI(get_ai_provider(settings), args.delay, cache, tag=settings.ai_model)

    results: list[dict[str, Any]] = []
    errors_in_a_row = 0
    # Windows keeps a database file locked for a moment after it is closed.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for name in args.data:
            cases = [case for case in ALL_CASES[name] if args.only in (None, case.category)]
            if not cases or errors_in_a_row >= MAX_PROVIDER_ERRORS:
                continue
            database = load_db(name, Path(tmp), args.seed)
            for case in cases:
                result = {"data": name, **run_case(case, ai, database)}
                results.append(result)
                CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
                failed = result["outcome"] == "provider_error"
                errors_in_a_row = errors_in_a_row + 1 if failed else 0
                if errors_in_a_row >= MAX_PROVIDER_ERRORS:
                    print(f"Stopped, the AI service keeps failing: {result['detail']}")
                    break
                if name in CONTROL:
                    continue
                print(
                    f"{'PASS' if result['passed'] else 'FAIL'}  {case.id:<30} {result['outcome']}"
                    f"{' (after a fix)' if result['needed_fix'] else ''}",
                    flush=True,
                )
                if not result["passed"]:
                    print(f"      {' '.join((result['sql'] or result['detail']).split())}")
    if not results:
        parser.error(f"no cases in category '{args.only}'")

    scored = [result for result in results if result["outcome"] != "provider_error"]
    accuracy = sum(result["passed"] for result in scored) / len(scored) if scored else 0.0
    by_data, by_category = defaultdict(list), defaultdict(list)
    for result in scored:
        by_data[result["data"]].append(result)
        by_category[result["category"]].append(result)

    print(f"\nModel: {settings.ai_model}, data seed {args.seed}")
    print(f"Accuracy: {accuracy:.1%} ({_score(scored)}, {len(results) - len(scored)} skipped)")
    print(f"First try: {_score(scored, 'first_try')}")
    for name, group in by_data.items():
        print(f"  {name:<12} {_score(group)}{'  (control)' if name in CONTROL else ''}")
    print("By category:", ", ".join(f"{name} {_score(g)}" for name, g in by_category.items()))
    print(f"Needed a second request: {sum(result['needed_fix'] for result in results)}")
    answered = [result for result in results if result["rows"] is not None]
    explained = sum(result["explanation"] is not None for result in answered)
    print(f"Explained: {explained} of {len(answered)} answers")
    print("Outcomes:", dict(Counter(result["outcome"] for result in results)))
    print(
        f"Tokens per question: {ai.tokens_in / len(results):.0f} in, "
        f"{ai.tokens_out / len(results):.0f} out"
    )
    print(f"Requests sent: {ai.sent}, the rest was cached")

    out = RESULTS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    report = {"model": settings.ai_model, "accuracy": accuracy, "results": results}
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved: {out}")
    return 0 if scored and accuracy >= args.min_accuracy else 1


if __name__ == "__main__":
    sys.exit(main())
