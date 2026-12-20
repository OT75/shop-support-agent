from support_agent.db import get_connection
from support_agent.tools import (
    calculate_refund,
    cancel_order,
    change_address,
    find_customer,
    get_order,
    return_item,
)

ANNA, MEHMET, LUKAS, FATIMA, SARA = 5, 4, 6, 9, 3


def test_find_customer_lists_orders():
    result = find_customer.invoke({"email": "  Anna.Schmidt@example.com "})
    assert result["id"] == ANNA
    assert {o["id"] for o in result["orders"]} == {1006, 1007, 1023}


def test_find_customer_unknown():
    assert "error" in find_customer.invoke({"email": "nobody@example.com"})


def test_get_order_computes_facts():
    result = get_order.invoke({"order_id": 1004, "customer_id": SARA})
    assert result["days_since_order"] == 45
    assert result["order_total"] == "€39.90"


def test_cancel_order_changes_status():
    cancel_order.invoke({"order_id": 1006, "customer_id": ANNA})
    with get_connection() as conn:
        row = conn.execute("SELECT status FROM orders WHERE id = 1006").fetchone()
    assert row["status"] == "cancelled"


def test_change_address():
    change_address.invoke(
        {"order_id": 1011, "new_address": "Neue Straße 1, 20095 Hamburg", "customer_id": FATIMA}
    )
    with get_connection() as conn:
        row = conn.execute("SELECT address FROM orders WHERE id = 1011").fetchone()
    assert row["address"] == "Neue Straße 1, 20095 Hamburg"


def test_return_item_returns_only_that_line(item_id):
    jeans = item_id(1008, "Jeans")
    result = return_item.invoke({"order_id": 1008, "item_id": jeans, "customer_id": LUKAS})
    assert result["refund"] == "€59.90"
    after = get_order.invoke({"order_id": 1008, "customer_id": LUKAS})
    assert [i["returned"] for i in after["items"]] == [False, True, False]


def test_calculate_refund_whole_order_and_one_line(item_id):
    assert calculate_refund.invoke({"order_id": 1024, "customer_id": FATIMA})["refund"] == "€378.00"
    case = item_id(1024, "Tablet Case")
    result = calculate_refund.invoke({"order_id": 1024, "item_id": case, "customer_id": FATIMA})
    assert result["refund"] == "€29.00"