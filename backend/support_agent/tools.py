from langchain.tools import tool

from support_agent.db import get_connection


@tool # Turns a Function to a LangChain Tool
def find_customer(email: str) -> dict:
    """Look up a customer by email address.

    Use this first, before discussing or changing any order, to identify the customer.
    Returns the customer's id, name, email and address, or an error if no customer has this email.
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, name, email, address FROM customers WHERE email = %s",
            (email.strip().lower(),),
        ).fetchone()
    if row is None:
        return {"error": f"No customer found with email {email}"}
    return row