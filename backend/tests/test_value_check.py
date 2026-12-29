"""Values the AI guesses are compared with the stored ones, on our side."""

from pathlib import Path

import pytest

from app.databases.sqlite import SQLiteDatabase
from app.services.ingest_service import UploadedFile, ingest_files
from app.services.value_check import align_values, describe_for_user, find_unmatched

ORDERS = """\
id,status,city,discount,sold_on,client_id
1,Cancelled,Prague,5,2025-01-02,1
2,ON_HOLD,prague,,2025-02-03,2
3,Delivered,Žďár,10,2025-03-04,1
4,delivered late,C++,,2025-03-05,3
"""
CLIENTS = "id,name,country\n1,Ann Lee,CZ\n2,Bob Ray,DE\n3,Cid Orr,DE\n"


@pytest.fixture
def shop(db_path: Path, database: SQLiteDatabase) -> SQLiteDatabase:
    files = {"orders.csv": ORDERS, "clients.csv": CLIENTS}
    ingest_files(db_path, [UploadedFile(name, text.encode()) for name, text in files.items()])
    return database


def align(database: SQLiteDatabase, sql: str) -> str:
    return align_values(database, database.get_schema(), sql, timeout_seconds=5)


def unmatched(database: SQLiteDatabase, sql: str) -> list[str]:
    found = find_unmatched(database, database.get_schema(), sql, timeout_seconds=5)
    return [item.condition for item in found]


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ("status = 'on hold'", "status = 'ON_HOLD'"),
        ("status <> 'On-Hold'", "status <> 'ON_HOLD'"),
        ("LOWER(status) = 'on hold'", "LOWER(status) = 'on_hold'"),
        ("status IN ('cancelled', 'nope')", "status IN ('Cancelled', 'nope')"),
        ("city = 'Zdar'", "city = 'Žďár'"),
        # The data has both spellings, so both count.
        ("city = 'Prague'", "city IN ('Prague', 'prague')"),
        ("city <> 'PRAGUE'", "NOT city IN ('Prague', 'prague')"),
        ("LOWER(city) = 'prague'", None),
        ("status = 'Cancelled'", None),
        ("status = 'canceled'", None),  # another word: not ours to decide
        ("city = 'C'", None),
        ("discount = 5", None),
        ("nope = 'on hold'", None),
    ],
)
def test_align_values(shop: SQLiteDatabase, condition: str, expected: str | None) -> None:
    sql = f"SELECT id FROM orders WHERE {condition}"
    assert align(shop, sql) == (f"SELECT id FROM orders WHERE {expected}" if expected else sql)


def test_align_values_finds_the_table_of_a_column(shop: SQLiteDatabase) -> None:
    sql = "SELECT 1 FROM orders AS o JOIN clients AS c ON c.id = o.client_id WHERE c.country = 'cz'"
    assert align(shop, sql).endswith("c.country = 'CZ'")
    assert align(shop, "SELECT 'cz' = country FROM") == "SELECT 'cz' = country FROM"  # broken SQL


@pytest.mark.parametrize(
    ("condition", "expected"),
    [
        ("status = 'canceled'", ["status = 'canceled'"]),
        ("status <> 'canceled'", ["status <> 'canceled'"]),
        ("LOWER(status) LIKE '%refund%'", ["LOWER(status) LIKE '%refund%'"]),
        ("status IN ('sent', 'shipped')", ["status IN ('sent', 'shipped')"]),
        ("discount = 0", ["discount = 0"]),
        ("status = 'x' AND city = 'y'", ["status = 'x'", "city = 'y'"]),
        # Something is found, or it is not a guess about a spelling:
        ("status = 'Cancelled'", []),
        ("status IN ('Cancelled', 'canceled')", []),
        ("status = 'canceled' OR city LIKE '%rag%'", []),
        ("discount = 0 OR discount IS NULL", []),
        ("discount = 7", []),
        ("sold_on LIKE '2031%'", []),
        ("strftime('%Y', sold_on) = '2031'", []),
        ("id IN (SELECT id FROM clients)", []),
    ],
)
def test_find_unmatched(shop: SQLiteDatabase, condition: str, expected: list[str]) -> None:
    assert unmatched(shop, f"SELECT COUNT(*) FROM orders WHERE {condition}") == expected


def test_find_unmatched_looks_everywhere_in_the_query(shop: SQLiteDatabase) -> None:
    assert unmatched(shop, "SELECT SUM(CASE WHEN status = 'lost' THEN 1 END) FROM orders")
    assert unmatched(shop, "SELECT 1 FROM orders UNION SELECT 1 FROM clients WHERE country = 'UK'")
    nested = "SELECT * FROM (SELECT client_id FROM orders o WHERE o.status = 'lost') AS x"
    assert unmatched(shop, nested) == ["o.status = 'lost'"]
    # A column of a subquery is not a stored one.
    assert not unmatched(
        shop, "WITH x AS (SELECT status AS s FROM orders) SELECT 1 FROM x WHERE s='?'"
    )


def test_the_user_sees_what_the_column_has(shop: SQLiteDatabase) -> None:
    def describe(sql: str) -> str:
        [item] = find_unmatched(shop, shop.get_schema(), sql, timeout_seconds=5)
        return describe_for_user(shop, item, timeout_seconds=5)

    assert describe("SELECT 1 FROM clients WHERE country LIKE '%ger%'") == (
        'No row has "ger" in country. It has: CZ, DE.'
    )


def test_the_user_gets_the_closest_value_of_a_long_column(
    db_path: Path, database: SQLiteDatabase
) -> None:
    names = "\n".join(["Tomas Novak", *(f"Person {i}" for i in range(20))])
    ingest_files(db_path, [UploadedFile("people.csv", f"name\n{names}\n".encode())])
    sql = "SELECT 1 FROM people WHERE name = '{}'"

    def describe(name: str) -> str:
        found = find_unmatched(database, database.get_schema(), sql.format(name), timeout_seconds=5)
        return describe_for_user(database, found[0], timeout_seconds=5)

    assert describe("Tomas Novk") == (
        'No row has "Tomas Novk" in name. Did you mean "Tomas Novak"?'
    )
    assert describe("Zoe Quinn") == 'No row has "Zoe Quinn" in name.'
