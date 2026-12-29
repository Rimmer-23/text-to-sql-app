"""Sample data: the model's short recipe becomes tables that can be joined and queried."""

import random
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.ai.base import AIProvider
from app.ai.factory import get_ai_provider
from app.databases.sqlite import SQLiteDatabase
from app.main import app
from app.services.query_service import run_query
from app.services.sample_data_service import build_sheets, create_sample_data, parse_recipe

RECIPE = """\
TOPIC: Night ferry for owls
TABLE owls
name: mix red, Old, Shy, Wise, Loud + Fox, Moss, Fog, Thorn, Bell
mood: pick calm restless furious
age: int 1..30
TABLE crossings
owl_id: ref owls
crossed_on: date
fare: real 2.5..40
rating?: int 1..5
"""


class FakeAI(AIProvider):
    def __init__(self, answer: str = RECIPE) -> None:
        self.answer = answer
        self.prompts: list[str] = []

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.prompts.append(user_prompt)
        return self.answer


def query(db_path: Path, sql: str) -> list[list]:
    return run_query(SQLiteDatabase(db_path), sql, max_rows=1000, timeout_seconds=5).rows


def test_recipe_becomes_related_tables(db_path: Path) -> None:
    sample = create_sample_data(FakeAI(), db_path, random.Random(1))

    assert sample.topic == "Night ferry for owls"
    owls, crossings = sample.tables
    assert [(c.name, c.type) for c in crossings.columns] == [
        ("id", "INTEGER"),
        ("owl_id", "INTEGER"),
        ("crossed_on", "TEXT"),
        ("fare", "REAL"),
        ("rating", "INTEGER"),
    ]
    assert 20 <= owls.row_count <= 50
    assert 150 <= crossings.row_count <= 400

    assert query(db_path, "SELECT COUNT(DISTINCT name) = COUNT(*) FROM owls") == [[1]]
    assert query(db_path, "SELECT COUNT(*) FROM owls WHERE name GLOB 'red*'") == [[0]]
    joined = "SELECT COUNT(*) FROM crossings AS c JOIN owls AS o ON o.id = c.owl_id"
    assert query(db_path, joined) == [[crossings.row_count]]
    moods = {mood for [mood] in query(db_path, "SELECT DISTINCT mood FROM owls")}
    assert moods == {"calm", "restless", "furious"}
    [[low, high, missing]] = query(
        db_path, "SELECT MIN(fare), MAX(fare), SUM(rating IS NULL) FROM crossings"
    )
    assert 2.5 <= low < high <= 40
    assert 0 < missing < crossings.row_count / 4
    days = [day for [day] in query(db_path, "SELECT crossed_on FROM crossings ORDER BY id")]
    assert days == sorted(days)


def test_each_request_suggests_other_ideas(db_path: Path) -> None:
    ai = FakeAI()
    for seed in range(5):
        create_sample_data(ai, db_path, random.Random(seed))
    assert len(set(ai.prompts)) == 5


def test_unusable_parts_of_a_recipe_are_skipped() -> None:
    topic, tables = parse_recipe("""```
**TOPIC: Moon mail**
Here are the tables:
TABLE Moon Offices
- id: int 1..5
- City Name: pick Dusty, Rocky
- height: int tall..short
- planet_id: ref planets
- staff: int 1,000..2,000
- shape: hexagon
TABLE lonely
name: pick a, b
```""")
    [sheet] = build_sheets(tables, random.Random(1))  # "lonely" has too few columns
    assert topic == "Moon mail"
    assert sheet.base_name == "moon_offices"
    assert list(sheet.frame.columns) == ["id", "city_name", "staff"]
    assert sheet.frame["staff"].between(1000, 2000).all()


@pytest.fixture
def workspace(client: TestClient) -> str:
    app.dependency_overrides[get_ai_provider] = lambda: FakeAI()
    return f"/api/workspaces/{client.post('/api/workspaces').json()['workspace_id']}"


def table_names(client: TestClient, workspace: str) -> list[str]:
    return [table["name"] for table in client.get(f"{workspace}/schema").json()["tables"]]


def upload(client: TestClient, workspace: str, name: str) -> None:
    files = [("files", (name, b"a,b\n1,2\n"))]
    assert client.post(f"{workspace}/files", files=files).status_code == 200


def test_new_sample_replaces_the_old_one_but_not_uploads(
    client: TestClient, workspace: str
) -> None:
    upload(client, workspace, "mine.csv")
    response = client.post(f"{workspace}/sample-data")
    assert response.status_code == 200
    assert response.json()["topic"] == "Night ferry for owls"
    assert [table["name"] for table in response.json()["tables"]] == ["owls", "crossings"]

    # A removed sample table frees its name, and the upload that takes it is not a sample.
    assert client.delete(f"{workspace}/tables/owls").status_code == 204
    upload(client, workspace, "owls.csv")
    assert client.post(f"{workspace}/sample-data").status_code == 200
    assert table_names(client, workspace) == ["crossings", "mine", "owls", "owls_2"]
    schema = client.get(f"{workspace}/schema").json()["tables"]
    assert next(table for table in schema if table["name"] == "owls")["row_count"] == 1


def test_unreadable_answer_changes_nothing(client: TestClient, workspace: str) -> None:
    client.post(f"{workspace}/sample-data")
    app.dependency_overrides[get_ai_provider] = lambda: FakeAI("Sorry, no ideas today.")
    response = client.post(f"{workspace}/sample-data")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "AI_ERROR"
    assert table_names(client, workspace) == ["crossings", "owls"]
