from langchain.messages import AIMessage

from support_agent.db import get_connection
from support_agent.graph import route, tools
from support_agent.tools import cancel_order, change_address, find_customer, get_order, return_item

ANNA, JONAS, SARA, MEHMET, LUKAS, DAVID, FATIMA, TOM = 5, 2, 3, 4, 6, 8, 9, 10


def _status(order_id):
    with get_connection() as conn:
        return conn.execute("SELECT status FROM orders WHERE id = %s", (order_id,)).fetchone()["status"]


def test_nothing_without_identified_customer():
    assert "error" in get_order.invoke({"order_id": 1006})


def test_cannot_see_someone_elses_order():
    result = get_order.invoke({"order_id": 1003, "customer_id": ANNA})
    assert result == {"error": "Order 1003 was not found for this customer."}


def test_cannot_cancel_shipped_order():
    assert "error" in cancel_order.invoke({"order_id": 1003, "customer_id": JONAS})
    assert _status(1003) == "shipped"


def test_cannot_cancel_someone_elses_order():
    assert "error" in cancel_order.invoke({"order_id": 1006, "customer_id": JONAS})
    assert _status(1006) == "placed"


def test_cannot_change_address_after_shipping():
    result = change_address.invoke({"order_id": 1016, "new_address": "X 1, 10115 Berlin", "customer_id": MEHMET})
    assert "error" in result


def test_empty_address_rejected():
    assert "error" in change_address.invoke({"order_id": 1011, "new_address": "   ", "customer_id": FATIMA})


def test_return_window(item_id):
    assert "error" in return_item.invoke({"order_id": 1004, "item_id": item_id(1004, "Desk Lamp"), "customer_id": SARA})
    assert "error" in return_item.invoke({"order_id": 1013, "item_id": item_id(1013, "Running Shoes"), "customer_id": TOM})
    ok = return_item.invoke({"order_id": 1012, "item_id": item_id(1012, "Notebook Set"), "customer_id": FATIMA})
    assert "error" not in ok


def test_no_double_return(item_id):
    result = return_item.invoke({"order_id": 1010, "item_id": item_id(1010, "Coffee Grinder"), "customer_id": DAVID})
    assert result == {"error": f"Item {item_id(1010, 'Coffee Grinder')} was already returned."}


def test_item_must_belong_to_order(item_id):
    jeans = item_id(1008, "Jeans")
    assert "error" in return_item.invoke({"order_id": 1001, "item_id": jeans, "customer_id": 1})


def test_thread_locked_to_one_customer():
    other = find_customer.invoke({"email": "lena.fischer@example.com", "customer_id": ANNA})
    assert "error" in other and "Lena" not in str(other)
    same = find_customer.invoke({"email": "anna.schmidt@example.com", "customer_id": ANNA})
    assert same["id"] == ANNA


def test_invalid_email_rejected():
    assert "error" in find_customer.invoke({"email": "not-an-email"})


def _state(customer_id, *calls):
    tool_calls = [{"name": n, "args": a, "id": f"call_{i}"} for i, (n, a) in enumerate(calls)]
    return {"customer_id": customer_id, "messages": [AIMessage(content="", tool_calls=tool_calls)]}


def test_model_cannot_override_customer_id():
    update = tools(_state(ANNA, ("cancel_order", {"order_id": 1003, "customer_id": JONAS})))
    assert "not found for this customer" in update["messages"][0].content
    assert _status(1003) == "shipped"


def test_bad_arguments_become_an_error_not_a_crash():
    update = tools(_state(ANNA, ("get_order", {"order_id": "abc"})))
    assert "Invalid arguments" in update["messages"][0].content


def test_unknown_tool_becomes_an_error():
    update = tools(_state(ANNA, ("refund_everything", {})))
    assert "Unknown tool" in update["messages"][0].content


def test_refused_big_return_skips_approval(item_id):
    jacket = item_id(1017, "Winter Jacket")
    assert route(_state(LUKAS, ("return_item", {"order_id": 1017, "item_id": jacket}))) == "tools"