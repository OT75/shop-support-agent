import pytest
from fastapi.testclient import TestClient
from langchain.messages import AIMessage

from support_agent import graph as graph_module
from support_agent.api import app

STAFF = {"X-Staff-Token": "test-token"}


class FakeModel:
    """Plays back prepared replies instead of calling OpenAI."""

    def __init__(self, *replies):
        self.replies = list(replies)

    def invoke(self, messages):
        return self.replies.pop(0)


def _call(name, args, call_id):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client


@pytest.fixture
def paused_thread(client, item_id, monkeypatch):
    item = item_id(1005, "Noise-Cancelling Headphones")
    model = FakeModel(
        _call("find_customer", {"email": "mehmet.yilmaz@example.com"}, "c1"),
        _call("return_item", {"order_id": 1005, "item_id": item}, "c2"),
        AIMessage(content="All done."),
    )
    monkeypatch.setattr(graph_module, "model", model)
    response = client.post("/chat", json={"message": "Return my headphones"}).json()
    assert response["reply"] is None
    assert response["pending_approval"]["refunds"][0]["refund"] == "€179.00"
    return response["thread_id"]


def test_chat_is_blocked_while_paused(client, paused_thread):
    response = client.post("/chat", json={"message": "hello?", "thread_id": paused_thread})
    assert response.status_code == 409


def test_customer_cannot_approve(client, paused_thread):
    body = {"thread_id": paused_thread, "decision": "approve"}
    assert client.post("/approve", json=body, headers={"X-Staff-Token": "wrong"}).status_code == 403
    assert client.post("/approve", json=body).status_code == 422


def test_approve_resumes_once(client, paused_thread):
    body = {"thread_id": paused_thread, "decision": "approve"}
    response = client.post("/approve", json=body, headers=STAFF)
    assert response.json()["reply"] == "All done."
    assert client.post("/approve", json=body, headers=STAFF).status_code == 409