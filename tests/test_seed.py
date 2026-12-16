from datetime import date

import pytest

from support_agent.db import get_connection
from support_agent.seed import seed


@pytest.fixture
def conn():
    seed()
    with get_connection() as conn:
        yield conn


def test_counts(conn):
    assert conn.execute("SELECT COUNT(*) AS n FROM customers").fetchone()["n"] == 10
    assert conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"] == 25


def test_edge_cases(conn):
    shipped = conn.execute("SELECT status FROM orders WHERE id = 1003").fetchone()
    assert shipped["status"] == "shipped"

    old = conn.execute("SELECT order_date FROM orders WHERE id = 1004").fetchone()
    assert (date.today() - old["order_date"]).days == 45

    n = conn.execute(
        "SELECT COUNT(*) AS n FROM orders WHERE customer_id = 5 AND status = 'placed'"
    ).fetchone()["n"]
    assert n == 2