from datetime import date

RETURN_WINDOW_DAYS = 30


def _owned_order(conn, customer_id, order_id):
    if customer_id is None:
        return None, "No customer identified yet. Use find_customer first."
    order = conn.execute(
        "SELECT id, status, order_date FROM orders WHERE id = %s AND customer_id = %s",
        (order_id, customer_id),
    ).fetchone()
    if order is None:
        return None, f"Order {order_id} was not found for this customer."
    return order, None


def check_view(conn, customer_id, order_id) -> str | None:
    return _owned_order(conn, customer_id, order_id)[1]


def check_cancel(conn, customer_id, order_id) -> str | None:
    order, error = _owned_order(conn, customer_id, order_id)
    if error:
        return error
    if order["status"] != "placed":
        return f"Order {order_id} is {order['status']}. Only placed orders can be cancelled."
    return None


def check_change_address(conn, customer_id, order_id) -> str | None:
    order, error = _owned_order(conn, customer_id, order_id)
    if error:
        return error
    if order["status"] != "placed":
        return (
            f"Order {order_id} is {order['status']}. "
            "The address can only be changed while an order is placed."
        )
    return None


def check_return(conn, customer_id, order_id, item_id) -> str | None:
    order, error = _owned_order(conn, customer_id, order_id)
    if error:
        return error
    if order["status"] != "delivered":
        return f"Order {order_id} is {order['status']}. Only delivered orders can be returned."
    days = (date.today() - order["order_date"]).days
    if days > RETURN_WINDOW_DAYS:
        return (
            f"Order {order_id} was placed {days} days ago. "
            f"Returns are only accepted within {RETURN_WINDOW_DAYS} days."
        )
    item = conn.execute(
        "SELECT returned FROM order_items WHERE id = %s AND order_id = %s",
        (item_id, order_id),
    ).fetchone()
    if item is None:
        return f"Item {item_id} is not part of order {order_id}."
    if item["returned"]:
        return f"Item {item_id} was already returned."
    return None