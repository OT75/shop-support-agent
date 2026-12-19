import pytest

from support_agent.db import get_connection
from support_agent.seed import seed
from support_agent.tools import (
    calculate_refund,
    cancel_order,
    change_address,
    find_customer,
    get_order,
    return_item,
)


@pytest.fixture(autouse=True)
def fresh_db():
    seed()


def test_find_customer_lists_orders():
    result = find_customer.invoke({"email": "  Anna.Schmidt@example.com "})
    assert result["id"] == 5
    assert {o["id"] for o in result["orders"]} == {1006, 1007, 1023}


def test_find_customer_unknown():
    assert "error" in find_customer.invoke({"email": "nobody@example.com"})


def test_get_order_computes_facts():
    result = get_order.invoke({"order_id": 1004})
    assert result["days_since_order"] == 45
    assert result["order_total"] == "€39.90"


def test_get_order_unknown():
    assert "error" in get_order.invoke({"order_id": 9999})


def test_cancel_order_changes_status():
    cancel_order.invoke({"order_id": 1006})
    with get_connection() as conn:
        row = conn.execute("SELECT status FROM orders WHERE id = 1006").fetchone()
    assert row["status"] == "cancelled"


def test_change_address():
    change_address.invoke({"order_id": 1011, "new_address": "Neue Straße 1, 20095 Hamburg"})
    with get_connection() as conn:
        row = conn.execute("SELECT address FROM orders WHERE id = 1011").fetchone()
    assert row["address"] == "Neue Straße 1, 20095 Hamburg"


def test_return_item_returns_only_that_line():
    order = get_order.invoke({"order_id": 1008})
    jeans = next(i for i in order["items"] if i["product"] == "Jeans")
    result = return_item.invoke({"order_id": 1008, "item_id": jeans["item_id"]})
    assert result["refund"] == "€59.90"

    after = get_order.invoke({"order_id": 1008})
    assert [i["returned"] for i in after["items"]] == [False, True, False]


def test_return_item_wrong_order():
    order = get_order.invoke({"order_id": 1008})
    item_id = order["items"][0]["item_id"]
    assert "error" in return_item.invoke({"order_id": 1001, "item_id": item_id})


def test_calculate_refund_whole_order_and_one_line():
    assert calculate_refund.invoke({"order_id": 1024})["refund"] == "€378.00"
    order = get_order.invoke({"order_id": 1024})
    case = next(i for i in order["items"] if i["product"] == "Tablet Case")
    assert calculate_refund.invoke({"order_id": 1024, "item_id": case["item_id"]})["refund"] == "€29.00"