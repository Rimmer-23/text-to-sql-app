"""Sample tables on a random topic, to try the app without having files at hand.

The model only writes a short recipe: a topic, columns, lists of values and ranges. The rows are
made here, so hundreds of them cost no more tokens than one.
"""

import random
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from app.ai.base import AIProvider
from app.errors import AppError, ErrorCode
from app.services.ingest_service import IngestedTable, ParsedSheet, replace_sample_tables
from app.utils.naming import normalize_column_name, normalize_table_name

# Two of these go into every request. A model asked for "any topic" keeps returning to the same
# few; a random pair is what makes each data set different.
PLACES = (
    "lighthouses, a space station, a night market, a volcano, an old library, a submarine, "
    "a circus, a desert railway, a botanical garden, an ice hotel, a castle, a flea market, "
    "the Moon, a haunted house, a mountain hut, a jazz club, a pirate harbor, a beehive, "
    "an amusement park, a coral reef, a museum of failures, a medieval town, a film studio, "
    "a truck stop, an airship, a monastery, a swamp, an underground city, a ski resort, "
    "a floating island, a zoo, a radio station"
).split(", ")
ACTIVITIES = (
    "postal service, auctions, cooking contests, weather records, lost property, dating, "
    "repair jobs, inventions, chess tournaments, rescue missions, dream analysis, "
    "insurance claims, pet grooming, treasure maps, noise complaints, tea tasting, "
    "robot rentals, time travel, "
    "cheese making, spy training, dance lessons, fossil trading, ghost sightings, bicycle races, "
    "perfume making, magic lessons, night shifts, recycling, book clubs, monster taming, "
    "tattoos, balloon flights"
).split(", ")

SOURCE_NAME = "sample data"
DATE_SPAN_DAYS = 2 * 365
EMPTY_SHARE = 0.08  # of the values in a column marked with "?"
MAX_THINGS = 50  # rows in a table that refers to no other; 7 x 7 names cover almost all
MAX_TABLES = 4
MAX_COLUMNS = 10
MAX_VALUES = 40
MAX_NUMBER = 10**12  # keeps a wild range inside SQLite's integers

_TABLE_LINE = re.compile(r"^TABLE\s+(.+)$", re.IGNORECASE)
_TOPIC_LINE = re.compile(r"^TOPIC\s*:\s*(.+)$", re.IGNORECASE)
_COLUMN_LINE = re.compile(r"^([^:?]+?)\s*(\?)?\s*:\s*([a-z]+)\b\s*(.*)$", re.IGNORECASE)
_RANGE = re.compile(r"^(-?\d+(?:\.\d+)?)\s*\.\.\s*(-?\d+(?:\.\d+)?)$")


@dataclass
class Column:
    name: str
    optional: bool
    kind: str
    argument: str


@dataclass
class Table:
    name: str
    columns: list[Column] = field(default_factory=list)


@dataclass
class SampleData:
    topic: str
    tables: list[IngestedTable]


def create_sample_data(
    ai: AIProvider, db_path: Path, rng: random.Random | None = None
) -> SampleData:
    """Invent tables and store them in place of the previous sample, never of uploaded files."""
    rng = rng or random.Random()
    topic, tables = parse_recipe(ai.design_sample_data(rng.choice(PLACES), rng.choice(ACTIVITIES)))
    sheets = build_sheets(tables, rng)
    if not sheets:
        raise AppError(
            ErrorCode.AI_ERROR, "The AI's sample data could not be read. Try again.", 502
        )
    return SampleData(topic=topic, tables=replace_sample_tables(db_path, sheets))


def parse_recipe(raw: str) -> tuple[str, list[Table]]:
    """Read the format described in SAMPLE_DATA_PROMPT. Lines that don't fit it are skipped."""
    topic = "Sample data"
    tables: list[Table] = []
    for raw_line in raw.splitlines():
        line = raw_line.strip().lstrip("-*#` ").rstrip("*` ")
        if match := _TOPIC_LINE.match(line):
            topic = match.group(1)[:100]
        elif match := _TABLE_LINE.match(line):
            tables.append(Table(normalize_table_name(match.group(1))))
        elif tables and (match := _COLUMN_LINE.match(line)):
            name, optional, kind, argument = match.groups()
            kind, argument = kind.lower(), argument.strip()
            if kind == "ref":
                argument = normalize_table_name(argument)
            tables[-1].columns.append(
                Column(normalize_column_name(name), bool(optional), kind, argument)
            )
    return topic, tables[:MAX_TABLES]


def build_sheets(tables: list[Table], rng: random.Random) -> list[ParsedSheet]:
    sheets: list[ParsedSheet] = []
    row_counts: dict[str, int] = {}  # of the tables a later one can refer to
    for table in tables:
        if table.name in row_counts:
            continue
        # Things happen more often than there are things: events get more rows.
        has_refs = any(col.kind == "ref" and col.argument in row_counts for col in table.columns)
        row_count = rng.randint(150, 400) if has_refs else rng.randint(20, MAX_THINGS)

        data: dict[str, list[Any]] = {}
        for column in table.columns[:MAX_COLUMNS]:
            if column.name == "id" or column.name in data:
                continue
            values = _make_values(column, row_count, row_counts, rng)
            if values is None:
                continue
            if column.optional:
                values = [None if rng.random() < EMPTY_SHARE else value for value in values]
            data[column.name] = values
        if len(data) < 2:
            continue

        frame = pd.DataFrame(data).convert_dtypes(convert_string=False)
        dates = [col.name for col in table.columns if col.kind == "date" and col.name in data]
        if dates:  # recorded as they happened, so IDs grow with time
            frame = frame.sort_values(dates[0], ignore_index=True)
        frame.insert(0, "id", range(1, row_count + 1))

        row_counts[table.name] = row_count
        sheets.append(ParsedSheet(SOURCE_NAME, table.name, frame, list(frame.columns)))
    return sheets


def _make_values(
    column: Column, count: int, row_counts: dict[str, int], rng: random.Random
) -> list[Any] | None:
    """Values for one column, or None if its recipe makes no sense."""
    match column.kind:
        case "mix":
            first, _, second = column.argument.partition("+")
            names = [f"{_title(a)} {_title(b)}" for a in _split(first) for b in _split(second)]
            if not names:
                return None
            rng.shuffle(names)
            if count > MAX_THINGS:  # an event mentions a name, it doesn't own it
                return _pick_unevenly(names, count, rng)
            return [
                names[i % len(names)] + (f" {i // len(names) + 1}" if i >= len(names) else "")
                for i in range(count)
            ]
        case "pick":
            options = _split(column.argument)
            return _pick_unevenly(options, count, rng) if options else None
        case "ref":
            if column.argument not in row_counts:
                return None
            return _pick_unevenly(range(1, row_counts[column.argument] + 1), count, rng)
        case "date":
            today = date.today()
            return [
                (today - timedelta(days=rng.randrange(DATE_SPAN_DAYS))).isoformat()
                for _ in range(count)
            ]
        case "int" | "real":
            match = _RANGE.match(column.argument.replace(",", ""))
            if match is None:
                return None
            low, high = sorted(
                max(-MAX_NUMBER, min(MAX_NUMBER, float(bound))) for bound in match.groups()
            )
            # Mostly small, mostly large, in the middle or flat: real numbers have a shape.
            shape = rng.choice([(1.5, 4), (4, 1.5), (3, 3), (1, 1)])
            digits = 0 if column.kind == "int" else 2
            numbers = [low + (high - low) * rng.betavariate(*shape) for _ in range(count)]
            return [int(round(n)) if digits == 0 else round(n, digits) for n in numbers]
        case _:
            return None


def _split(text: str) -> list[str]:
    # The model sometimes forgets the commas and writes a list of single words.
    parts = text.split() if "," not in text and len(text.split()) > 2 else text.split(",")
    values = [value.strip(" .\"'")[:60] for value in parts]
    return list(dict.fromkeys(value for value in values if value))[:MAX_VALUES]


def _title(name: str) -> str:
    """The model often writes names in lower case, sometimes in snake_case."""
    return name.replace("_", " ").title() if name.islower() else name


def _pick_unevenly(options: Any, count: int, rng: random.Random) -> list[Any]:
    """Some options are popular and some rare, so "which is the most ..." has an answer."""
    weights = [rng.uniform(0.2, 1) for _ in options]
    return rng.choices(options, weights=weights, k=count)
