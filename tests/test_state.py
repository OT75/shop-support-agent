from langchain.messages import AIMessage, HumanMessage
from langgraph.graph.message import add_messages

from support_agent.graph import tools
from support_agent.seed import seed


def test_add_messages_appends_and_replaces_by_id():
    first = HumanMessage(content="hi", id="1")
    merged = add_messages([first], [HumanMessage(content="there", id="2")])
    assert [m.content for m in merged] == ["hi", "there"]

    merged = add_messages(merged, [HumanMessage(content="hello", id="1")])
    assert [m.content for m in merged] == ["hello", "there"]


def _call(name, args):
    return {"messages": [AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": "call_1"}])]}


def test_tool_node_sets_customer_id_from_result():
    seed()
    update = tools(_call("find_customer", {"email": "anna.schmidt@example.com"}))
    assert update["customer_id"] == 5
    assert update["messages"][0].tool_call_id == "call_1"


def test_tool_node_keeps_customer_id_on_unknown_email():
    update = tools(_call("find_customer", {"email": "nobody@example.com"}))
    assert "customer_id" not in update