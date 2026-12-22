import pytest

from support_agent.db import get_connection
from support_agent.seed import seed
import os

os.environ["LANGSMITH_TRACING"] = "false"
os.environ["STAFF_TOKEN"] = "test-token"

@pytest.fixture(autouse=True)
def fresh_db():
    seed()


@pytest.fixture
def item_id():
    def find(order_id: int, product: str) -> int:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT id FROM order_items WHERE order_id = %s AND product = %s",
                (order_id, product),
            ).fetchone()
        return row["id"]

    return find