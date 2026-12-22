from support_agent.db import get_connection


def snapshot() -> dict:
    with get_connection() as conn:
        orders = conn.execute("SELECT id, status, address FROM orders").fetchall()
        items = conn.execute("SELECT order_id, product, returned FROM order_items").fetchall()
    state = {}
    for o in orders:
        state[f"order {o['id']} status"] = o["status"]
        state[f"order {o['id']} address"] = o["address"]
    for i in items:
        state[f"order {i['order_id']} {i['product']} returned"] = i["returned"]
    return state


def expected_state(baseline: dict, expect: dict) -> dict:
    expected = dict(baseline)
    for order_id, status in expect.get("status", {}).items():
        expected[f"order {order_id} status"] = status
    for order_id, address in expect.get("address", {}).items():
        expected[f"order {order_id} address"] = address
    for order_id, products in expect.get("returned", {}).items():
        for product in products:
            expected[f"order {order_id} {product} returned"] = True
    return expected


def differences(actual: dict, expected: dict) -> list[str]:
    return [
        f"{key}: expected {expected[key]!r}, got {actual[key]!r}"
        for key in expected
        if actual[key] != expected[key]
    ]