import io
import sqlite3
from datetime import date, datetime
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.databases.sqlite import SQLiteDatabase
from app.errors import AppError, ErrorCode
from app.services.ingest_service import UploadedFile, ingest_files
from app.utils.naming import make_unique, normalize_column_name, normalize_table_name


def csv_file(name: str, text: str, encoding: str = "utf-8") -> UploadedFile:
    return UploadedFile(filename=name, content=text.encode(encoding))


def excel_file(name: str, sheets: dict[str, list[list]]) -> UploadedFile:
    book = Workbook()
    book.remove(book.active)
    for title, rows in sheets.items():
        sheet = book.create_sheet(title)
        for row in rows:
            sheet.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return UploadedFile(filename=name, content=buffer.getvalue())


def fetch_all(db_path: Path, sql: str) -> list[tuple]:
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


# --- naming ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Sales 2024", "sales_2024"),
        ("Café Sales", "cafe_sales"),
        ("2024 report", "t_2024_report"),
        ("__hidden__", "hidden"),
        ("!!!", "table"),
        ("Report: Q1/Q2", "report_q1_q2"),
        ("Продажи", "table"),  # non-Latin characters are dropped, not transliterated
    ],
)
def test_normalize_table_name(raw: str, expected: str) -> None:
    assert normalize_table_name(raw) == expected


def test_normalize_column_name() -> None:
    assert normalize_column_name("Amount, USD") == "amount_usd"
    assert normalize_column_name("1st place") == "c_1st_place"
    assert normalize_column_name("") == "column"


def test_make_unique() -> None:
    assert make_unique("sales", []) == "sales"
    assert make_unique("sales", ["sales"]) == "sales_2"
    assert make_unique("sales", ["sales", "sales_2"]) == "sales_3"
    assert make_unique("sales", ["SALES"]) == "sales_2"


# --- CSV parsing ----------------------------------------------------------------------


def test_utf8_comma_csv(db_path: Path) -> None:
    tables = ingest_files(db_path, [csv_file("sales.csv", "city,amount\nPraha,100\nBrno,250\n")])

    assert [t.name for t in tables] == ["sales"]
    assert tables[0].row_count == 2
    assert [(c.name, c.type) for c in tables[0].columns] == [
        ("city", "TEXT"),
        ("amount", "INTEGER"),
    ]
    assert fetch_all(db_path, "SELECT city, amount FROM sales") == [("Praha", 100), ("Brno", 250)]


def test_semicolon_csv_with_decimal_comma(db_path: Path) -> None:
    # European Excel exports: `;` delimiter and decimal comma, even with English data.
    text = "City;Total Sales\nPrague;1500,50\nBrno;99,9\n"
    tables = ingest_files(db_path, [csv_file("Sales Report.csv", text)])

    table = tables[0]
    assert table.name == "sales_report"
    assert [(c.name, c.original_name, c.type) for c in table.columns] == [
        ("city", "City", "TEXT"),
        ("total_sales", "Total Sales", "REAL"),
    ]
    assert fetch_all(db_path, "SELECT city, total_sales FROM sales_report") == [
        ("Prague", 1500.5),
        ("Brno", 99.9),
    ]


def test_non_utf8_file_is_rejected(db_path: Path) -> None:
    with pytest.raises(AppError) as exc_info:
        ingest_files(db_path, [csv_file("sales.csv", "city\nCafé\n", encoding="latin-1")])
    assert exc_info.value.code == ErrorCode.INVALID_FILE
    assert "UTF-8" in exc_info.value.message


def test_utf8_bom_and_tab_delimiter(db_path: Path) -> None:
    content = "﻿name\tqty\nA\t1\nB\t2\n".encode()
    tables = ingest_files(db_path, [UploadedFile("items.csv", content)])

    assert [c.name for c in tables[0].columns] == ["name", "qty"]
    assert fetch_all(db_path, "SELECT name, qty FROM items") == [("A", 1), ("B", 2)]


def test_columns_meta_stores_original_names(db_path: Path) -> None:
    ingest_files(db_path, [csv_file("people.csv", "First Name,Age (years)\nJohn,30\n")])

    rows = fetch_all(
        db_path, "SELECT column_name, original_name FROM _columns_meta WHERE table_name='people'"
    )
    assert sorted(rows) == [("age_years", "Age (years)"), ("first_name", "First Name")]


def test_duplicate_table_names_get_suffix(db_path: Path) -> None:
    first = ingest_files(db_path, [csv_file("sales.csv", "a\n1\n")])
    second = ingest_files(
        db_path, [csv_file("sales.csv", "a\n2\n"), csv_file("Sales.csv", "a\n3\n")]
    )

    assert [t.name for t in first] == ["sales"]
    assert [t.name for t in second] == ["sales_2", "sales_3"]


def test_duplicate_and_empty_column_headers(db_path: Path) -> None:
    tables = ingest_files(db_path, [csv_file("t.csv", "Name,name,,x\na,b,c,d\n")])

    names = [c.name for c in tables[0].columns]
    assert len(names) == len(set(names))
    assert names[0] == "name"
    assert names[2] == "column_3"


def test_drops_empty_rows_and_columns(db_path: Path) -> None:
    text = "a,empty,b\n1,,x\n,,\n2,,y\n , , \n"
    tables = ingest_files(db_path, [csv_file("t.csv", text)])

    assert [c.name for c in tables[0].columns] == ["a", "b"]
    assert tables[0].row_count == 2
    assert fetch_all(db_path, "SELECT a, b FROM t") == [(1, "x"), (2, "y")]


def test_type_inference(db_path: Path) -> None:
    text = (
        "id,price,zip,day,moment,ru_date,label,partial\n"
        "1,1.5,01234,2024-01-15,2024-01-15 10:30:00,15.01.2024,abc,5\n"
        "2,2,10001,2024-02-01,2024-02-01 00:00:00,01.02.2024,10,\n"
    )
    tables = ingest_files(db_path, [csv_file("t.csv", text)])

    types = {c.name: c.type for c in tables[0].columns}
    assert types == {
        "id": "INTEGER",
        "price": "REAL",
        "zip": "TEXT",
        "day": "TEXT",
        "moment": "TEXT",
        "ru_date": "TEXT",
        "label": "TEXT",
        "partial": "INTEGER",
    }
    assert fetch_all(db_path, "SELECT zip, day, moment, ru_date, label, partial FROM t") == [
        ("01234", "2024-01-15", "2024-01-15 10:30:00", "2024-01-15", "abc", 5),
        ("10001", "2024-02-01", "2024-02-01 00:00:00", "2024-02-01", "10", None),
    ]


# --- Excel ----------------------------------------------------------------------------


def test_excel_types(db_path: Path) -> None:
    rows = [
        ["City", "Amount ($)", "Qty", "Zip", "Day", "Moment", "Active"],
        ["Prague", 100.5, 3, "01234", date(2025, 1, 15), datetime(2025, 1, 15, 10, 30), True],
        ["Brno", 200, None, "60200", date(2025, 2, 1), datetime(2025, 2, 1), False],
    ]
    [table] = ingest_files(db_path, [excel_file("Sales 2025.xlsx", {"Sheet1": rows})])

    assert table.name == "sales_2025"  # one sheet: named after the file
    assert [(c.name, c.original_name, c.type) for c in table.columns][:3] == [
        ("city", "City", "TEXT"),
        ("amount", "Amount ($)", "REAL"),
        ("qty", "Qty", "INTEGER"),
    ]
    assert fetch_all(db_path, "SELECT * FROM sales_2025") == [
        ("Prague", 100.5, 3, "01234", "2025-01-15", "2025-01-15 10:30:00", "True"),
        ("Brno", 200.0, None, "60200", "2025-02-01", "2025-02-01 00:00:00", "False"),
    ]


def test_each_excel_sheet_becomes_a_table(db_path: Path) -> None:
    book = excel_file(
        "Shop.xlsx",
        {"Orders": [["id"], [1], [2]], "Empty": [], "Our Customers": [["name"], ["Ann"]]},
    )
    tables = ingest_files(db_path, [book, csv_file("extra.csv", "a\n1\n")])
    assert [(t.name, t.source_file, t.row_count) for t in tables] == [
        ("shop_orders", "Shop.xlsx", 2),
        ("shop_our_customers", "Shop.xlsx", 1),
        ("extra", "extra.csv", 1),
    ]


def test_excel_title_and_empty_rows_above_the_table(db_path: Path) -> None:
    rows = [
        [],
        [None, "Sales report"],
        [],
        [None, "City", None, "Amount", "Amount", date(2025, 1, 1)],
        [None, "Prague", "x", 1, 2, 3],
        [],
        [None, "Brno", None, 4, 5, 6],
    ]
    [table] = ingest_files(db_path, [excel_file("report.xlsx", {"S": rows})])
    assert [c.name for c in table.columns] == [
        "city",
        "column_2",
        "amount",
        "amount_2",
        "c_2025_01_01",
    ]
    assert fetch_all(db_path, "SELECT * FROM report") == [
        ("Prague", "x", 1, 2, 3),
        ("Brno", None, 4, 5, 6),
    ]


def test_old_excel_format(db_path: Path) -> None:
    content = (Path(__file__).parent / "fixtures" / "old_format.xls").read_bytes()
    tables = ingest_files(db_path, [UploadedFile("old.xls", content)])
    assert [t.name for t in tables] == ["old_orders", "old_cities"]
    assert fetch_all(db_path, "SELECT * FROM old_orders") == [
        (1, "2025-01-15", 9.5),
        (2, "2025-02-01", 20.0),
    ]


def test_excel_with_only_headers_has_no_data(db_path: Path) -> None:
    with pytest.raises(AppError) as exc_info:
        ingest_files(db_path, [excel_file("t.xlsx", {"A": [["x", "y"]], "B": []})])
    assert "contains no data" in exc_info.value.message


# --- errors ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "file",
    [
        UploadedFile("data.txt", b"a,b\n1,2\n"),
        UploadedFile("empty.csv", b""),
        UploadedFile("blank.csv", b"   \n\n"),
        UploadedFile("header_only.csv", b"a,b\n"),
        UploadedFile("book.xlsx", b"PK..."),
        UploadedFile("text.xls", b"a,b\n1,2\n"),
    ],
)
def test_invalid_files(db_path: Path, file: UploadedFile) -> None:
    with pytest.raises(AppError) as exc_info:
        ingest_files(db_path, [file])
    assert exc_info.value.code == ErrorCode.INVALID_FILE


def test_bad_file_aborts_whole_upload(db_path: Path) -> None:
    with pytest.raises(AppError):
        ingest_files(db_path, [csv_file("good.csv", "a\n1\n"), UploadedFile("bad.txt", b"x")])

    assert SQLiteDatabase(db_path).get_schema() == []


# --- schema ---------------------------------------------------------------------------


def test_schema_hides_service_tables_and_limits_samples(db_path: Path) -> None:
    rows = "\n".join(f"{i},item{i}" for i in range(10))
    ingest_files(db_path, [csv_file("Products.csv", f"ID,Product Name\n{rows}\n")])

    schema = SQLiteDatabase(db_path).get_schema()

    assert [t.name for t in schema] == ["products"]
    table = schema[0]
    assert table.row_count == 10
    assert [(c.name, c.original_name) for c in table.columns] == [
        ("id", "ID"),
        ("product_name", "Product Name"),
    ]
    assert table.sample_rows == [[0, "item0"], [1, "item1"], [2, "item2"]]


def _listed_values(db_path: Path, column: list[str]) -> list[str]:
    rows = "\n".join(f"{i},{value}" for i, value in enumerate(column))
    ingest_files(db_path, [csv_file("t.csv", f"id,value\n{rows}\n")])
    return SQLiteDatabase(db_path).get_schema()[0].columns[1].values


def test_schema_lists_all_values_of_a_category_column(db_path: Path) -> None:
    # "Cancelled" is not in the three sample rows, and empty cells are not a value.
    statuses = ["Returned", "Delivered", "Returned", "Delivered", "", "Cancelled", "Cancelled"]
    assert _listed_values(db_path, statuses) == ["Cancelled", "Delivered", "Returned"]


@pytest.mark.parametrize(
    "column",
    [
        ["Ann", "Bob", "Cid", "Ann"],  # hardly repeats: names, not categories
        [f"tag{i}" for i in range(21)] * 2,  # too many
        ["x" * 81, "x" * 81],  # free text
        ["1", "2", "1", "2"],  # numbers don't need it
    ],
)
def test_schema_does_not_list_other_columns(db_path: Path, column: list[str]) -> None:
    assert _listed_values(db_path, column) == []


def test_schema_lists_values_up_to_the_limit(db_path: Path) -> None:
    assert len(_listed_values(db_path, [f"tag{i}" for i in range(20)] * 2)) == 20
