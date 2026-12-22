from langchain.tools import tool

from support_agent.db import get_connection

from datetime import date

import re
from typing import Annotated

from langchain_core.tools import InjectedToolArg

from support_agent.policy import check_cancel, check_change_address, check_return, check_view

CustomerId = Annotated[int | None, InjectedToolArg]
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")



def _eur(cents: int) -> str:  # _ means its an internal helper and not a tool
    return f"€{cents // 100}.{cents % 100:02d}"


def refund_cents(order_id: int, item_id: int | None = None) -> int:
    query = (
        "SELECT price_cents, quantity FROM order_items "
        "WHERE order_id = %s AND returned = FALSE"
    )
    params = [order_id]
    if item_id is not None:
        query += " AND id = %s"
        params.append(item_id)
    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return sum(r["price_cents"] * r["quantity"] for r in rows)



@tool
def find_customer(email: str, customer_id: CustomerId = None) -> dict:
    """Look up a customer by email and list their orders.

    Use this first, before discussing or changing any order.
    Returns the customer's id, name and address, plus their orders (id, status, date, products),
    or an error if no customer has this email.
    """
    email = email.strip().lower()
    if not EMAIL_PATTERN.match(email):
        return {"error": "That doesn't look like a valid email address."}

    with get_connection() as conn:
        customer = conn.execute(
            "SELECT id, name, email, address FROM customers WHERE email = %s", (email,)
        ).fetchone()
        if customer is None:
            return {"error": f"No customer found with email {email}"}
        if customer_id is not None and customer["id"] != customer_id:
            return {
                "error": "This conversation is already linked to another customer. "
                "Start a new conversation to help a different customer."
            }

        orders = conn.execute(
            """
            SELECT o.id, o.status, o.order_date,
                   string_agg(i.product, ', ' ORDER BY i.id) AS products
            FROM orders o
            JOIN order_items i ON i.order_id = o.id
            WHERE o.customer_id = %s
            GROUP BY o.id
            ORDER BY o.order_date DESC
            """,
            (customer["id"],),
        ).fetchall()

    return {**customer, "orders": orders}



@tool
def get_order(order_id: int, customer_id: CustomerId = None) -> dict:
    """Get the full details of one order: status, date, days since ordering, shipping address,
    and its items with item_id, prices, quantities and whether each was already returned.

    Use this before any change to an order, to check its status and find the right item_id.
    """
    with get_connection() as conn:
        error = check_view(conn, customer_id, order_id)
        if error:
            return {"error": error}
        order = conn.execute(
            "SELECT id, customer_id, status, order_date, address FROM orders WHERE id = %s",
            (order_id,),
        ).fetchone()
        if order is None:
            return {"error": f"Order {order_id} not found"}

        items = conn.execute(
            "SELECT id, product, price_cents, quantity, returned "
            "FROM order_items WHERE order_id = %s ORDER BY id",
            (order_id,),
        ).fetchall()

    total = sum(i["price_cents"] * i["quantity"] for i in items)
    return {
        **order,
        "days_since_order": (date.today() - order["order_date"]).days,
        "items": [
            {
                "item_id": i["id"],
                "product": i["product"],
                "unit_price": _eur(i["price_cents"]),
                "quantity": i["quantity"],
                "line_total": _eur(i["price_cents"] * i["quantity"]),
                "returned": i["returned"],
            }
            for i in items
        ],
        "order_total": _eur(total),
    }



@tool
def cancel_order(order_id: int, customer_id: CustomerId = None) -> dict:
    """Cancel an order. Only call this after the customer has explicitly confirmed.
    Refunds over €100 are fine to request: the system pauses for human approval automatically."""
    with get_connection() as conn:
        error = check_cancel(conn, customer_id, order_id)
        if error:
            return {"error": error}
        conn.execute("UPDATE orders SET status = 'cancelled' WHERE id = %s", (order_id,))
    return {"order_id": order_id, "status": "cancelled"}


@tool
def change_address(order_id: int, new_address: str, customer_id: CustomerId = None) -> dict:
    """Change the shipping address of an order. Only call this after the customer has explicitly confirmed."""
    new_address = new_address.strip()
    if not 1 <= len(new_address) <= 200:
        return {"error": "Please provide a valid address (1-200 characters)."}
    with get_connection() as conn:
        error = check_change_address(conn, customer_id, order_id)
        if error:
            return {"error": error}
        conn.execute("UPDATE orders SET address = %s WHERE id = %s", (new_address, order_id))
    return {"order_id": order_id, "new_address": new_address}


@tool
def return_item(order_id: int, item_id: int, customer_id: CustomerId = None) -> dict:
    """Return one item (a whole order line) from an order. Get the item_id from get_order first.
    Only call this after the customer has explicitly confirmed.
    Refunds over €100 are fine to request: the system pauses for human approval automatically."""
    with get_connection() as conn:
        error = check_return(conn, customer_id, order_id, item_id)
        if error:
            return {"error": error}
        row = conn.execute(
            "UPDATE order_items SET returned = TRUE WHERE id = %s "
            "RETURNING product, price_cents, quantity",
            (item_id,),
        ).fetchone()
    return {
        "order_id": order_id,
        "item_id": item_id,
        "product": row["product"],
        "refund": _eur(row["price_cents"] * row["quantity"]),
    }

@tool
def calculate_refund(order_id: int, item_id: int | None = None, customer_id: CustomerId = None) -> dict:
    """Calculate the refund amount without changing anything.

    With item_id: the refund for returning that one line. Without item_id: the refund for
    cancelling the whole order (all lines not yet returned). Use this to tell the customer
    the amount before they confirm.
    """
    with get_connection() as conn:
        error = check_view(conn, customer_id, order_id)
    if error:
        return {"error": error}
    cents = refund_cents(order_id, item_id)
    if cents == 0:
        return {"error": "No refundable items found for this order/item"}
    return {"order_id": order_id, "item_id": item_id, "refund": _eur(cents)}