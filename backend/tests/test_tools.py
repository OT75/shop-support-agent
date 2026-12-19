from support_agent.seed import seed
from support_agent.tools import find_customer


def test_find_customer_found():
    seed()
    result = find_customer.invoke({"email": "  Anna.Schmidt@example.com "})
    assert result["id"] == 5


def test_find_customer_unknown():
    result = find_customer.invoke({"email": "nobody@example.com"})
    assert "error" in result