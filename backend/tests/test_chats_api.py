"""Chats: questions and answers are remembered, and follow-ups see the conversation."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.ai.base import AIProvider
from app.ai.factory import get_ai_provider
from app.main import app
from app.services import chat_service

CHAT = "11111111-1111-4111-8111-111111111111"
OTHER_CHAT = "22222222-2222-4222-8222-222222222222"


class FakeAI(AIProvider):
    def __init__(self) -> None:
        self.answer = "SELECT city, amount FROM sales"
        self.prompts: list[str] = []
        self.before_answer = lambda: None

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.prompts.append(user_prompt)
        self.before_answer()
        return self.answer


@pytest.fixture
def fake_ai(client: TestClient) -> Iterator[FakeAI]:
    fake = FakeAI()
    app.dependency_overrides[get_ai_provider] = lambda: fake
    yield fake


@pytest.fixture
def workspace(client: TestClient) -> str:
    """URL of a workspace with one table."""
    url = f"/api/workspaces/{client.post('/api/workspaces').json()['workspace_id']}"
    csv = b"City,Amount\nPrague,100\nBrno,250\n"
    assert client.post(f"{url}/files", files=[("files", ("sales.csv", csv))]).status_code == 200
    return url


def ask(client: TestClient, workspace: str, question: str, chat: str = CHAT):
    return client.post(f"{workspace}/chats/{chat}/messages", json={"question": question})


def titles(client: TestClient, workspace: str) -> list[str]:
    return [chat["title"] for chat in client.get(f"{workspace}/chats").json()["chats"]]


def test_first_question_starts_a_chat(client: TestClient, fake_ai: FakeAI, workspace: str) -> None:
    assert titles(client, workspace) == []

    response = ask(client, workspace, "  Show \n all sales ")

    assert response.status_code == 200
    message = response.json()
    assert message["error"] is None
    assert message["result"]["rows"] == [["Prague", 100], ["Brno", 250]]
    assert titles(client, workspace) == ["Show all sales"]

    chat = client.get(f"{workspace}/chats/{CHAT}").json()
    assert chat["title"] == "Show all sales"
    assert chat["messages"] == [message]


def test_explanation_is_returned_and_remembered(
    client: TestClient, fake_ai: FakeAI, workspace: str
) -> None:
    fake_ai.answer = "SELECT COUNT(*) AS n FROM sales\nEXPLANATION: Counts all sales."
    message = ask(client, workspace, "How many?").json()
    assert message["result"]["explanation"] == "Counts all sales."
    assert "EXPLANATION" not in message["result"]["sql"]
    assert client.get(f"{workspace}/chats/{CHAT}").json()["messages"] == [message]


def test_follow_up_sees_earlier_questions_but_not_results(
    client: TestClient, fake_ai: FakeAI, workspace: str
) -> None:
    fake_ai.answer = "SELECT amount AS secret_total FROM sales WHERE city = 'Brno'"
    ask(client, workspace, "Sales in Brno")
    ask(client, workspace, "And in Prague?")
    ask(client, workspace, "Unrelated", chat=OTHER_CHAT)

    first, second, unrelated = fake_ai.prompts
    assert "Earlier in this conversation" not in first
    assert "Question: Sales in Brno\nSQL:\nSELECT" in second
    assert "secret_total" in second
    assert second.count("250") == first.count("250")  # only from the schema's sample rows
    assert second.endswith("Question: And in Prague?")
    assert "Sales in Brno" not in unrelated


def test_history_is_limited_to_recent_answers(
    client: TestClient, fake_ai: FakeAI, workspace: str
) -> None:
    for number in range(chat_service.MAX_HISTORY + 2):
        ask(client, workspace, f"question {number}")
    assert "question 0" not in fake_ai.prompts[-1]
    assert "question 1" in fake_ai.prompts[-1]


def test_failures_are_remembered_but_not_sent_to_the_ai(
    client: TestClient, fake_ai: FakeAI, workspace: str
) -> None:
    fake_ai.answer = "DROP TABLE sales"
    response = ask(client, workspace, "Delete everything")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "SQL_NOT_ALLOWED"

    [message] = client.get(f"{workspace}/chats/{CHAT}").json()["messages"]
    assert message["result"] is None
    assert message["error"] == {**response.json()["error"], "status": 400}

    ask(client, workspace, "Again")
    assert "Delete everything" not in fake_ai.prompts[-1]


def test_latest_active_chat_is_listed_first(
    client: TestClient, fake_ai: FakeAI, workspace: str
) -> None:
    ask(client, workspace, "first")
    ask(client, workspace, "second", chat=OTHER_CHAT)
    assert titles(client, workspace) == ["second", "first"]


def test_delete_chat(client: TestClient, fake_ai: FakeAI, workspace: str) -> None:
    ask(client, workspace, "first")
    ask(client, workspace, "second", chat=OTHER_CHAT)

    assert client.delete(f"{workspace}/chats/{CHAT}").status_code == 204

    assert titles(client, workspace) == ["second"]
    for response in (
        client.get(f"{workspace}/chats/{CHAT}"),
        client.delete(f"{workspace}/chats/{CHAT}"),
    ):
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "CHAT_NOT_FOUND"

    # Asking under the same id starts over: the old messages are really gone.
    ask(client, workspace, "third")
    assert len(client.get(f"{workspace}/chats/{CHAT}").json()["messages"]) == 1


def test_chat_deleted_while_answering_stays_deleted(
    client: TestClient, fake_ai: FakeAI, workspace: str
) -> None:
    ask(client, workspace, "first")
    fake_ai.before_answer = lambda: client.delete(f"{workspace}/chats/{CHAT}")

    assert ask(client, workspace, "second").json()["error"]["code"] == "CHAT_NOT_FOUND"
    assert titles(client, workspace) == []


def test_chats_are_out_of_reach_of_generated_sql(
    client: TestClient, fake_ai: FakeAI, workspace: str
) -> None:
    ask(client, workspace, "private question")
    fake_ai.answer = "SELECT * FROM messages"
    assert ask(client, workspace, "?").json()["error"]["message"] == "no such table: messages"
    tables = client.get(f"{workspace}/schema").json()["tables"]
    assert [table["name"] for table in tables] == ["sales"]


def test_chats_belong_to_one_workspace(client: TestClient, fake_ai: FakeAI, workspace: str) -> None:
    ask(client, workspace, "mine")
    other = f"/api/workspaces/{client.post('/api/workspaces').json()['workspace_id']}"
    assert titles(client, other) == []
    assert client.get(f"{other}/chats/{CHAT}").status_code == 404
    assert client.get(f"/api/workspaces/{uuid.uuid4()}/chats").status_code == 404


def test_question_without_tables_is_not_remembered(client: TestClient, fake_ai: FakeAI) -> None:
    empty = f"/api/workspaces/{client.post('/api/workspaces').json()['workspace_id']}"
    assert ask(client, empty, "anything").json()["error"]["code"] == "INVALID_REQUEST"
    assert fake_ai.prompts == []
    assert client.get(f"{empty}/chats/{CHAT}").status_code == 404


def test_chat_id_must_be_a_uuid(client: TestClient, fake_ai: FakeAI, workspace: str) -> None:
    response = client.get(f"{workspace}/chats/not-a-uuid")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
