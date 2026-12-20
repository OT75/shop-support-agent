from langchain.messages import AIMessage

from support_agent.graph import pending_refunds, route
from support_agent.seed import seed
from support_agent.tools import get_order


LENA, MEHMET, FATIMA, TOM = 1, 4, 9, 10


def _state(customer_id, *calls):
    tool_calls = [{"name": n, "args": a, "id": f"call_{i}"} for i, (n, a) in enumerate(calls)]
    return {"customer_id": customer_id, "messages": [AIMessage(content="", tool_calls=tool_calls)]}


def test_small_return_goes_straight_to_tools(item_id):
    state = _state(LENA, ("return_item", {"order_id": 1001, "item_id": item_id(1001, "Wireless Mouse")}))
    assert route(state) == "tools"


def test_big_return_needs_approval(item_id):
    state = _state(MEHMET, ("return_item", {"order_id": 1005, "item_id": item_id(1005, "Noise-Cancelling Headphones")}))
    assert route(state) == "approval"
    assert pending_refunds(state)[0]["refund"] == "€179.00"


def test_big_cancel_needs_approval():
    assert route(_state(TOM, ("cancel_order", {"order_id": 1020}))) == "approval"


def test_reading_a_big_order_never_needs_approval():
    assert route(_state(MEHMET, ("get_order", {"order_id": 1005}))) == "tools"


def test_mixed_tablet_order(item_id):
    case, tablet = item_id(1024, "Tablet Case"), item_id(1024, "Tablet")
    assert route(_state(FATIMA, ("return_item", {"order_id": 1024, "item_id": case}))) == "tools"
    assert route(_state(FATIMA, ("return_item", {"order_id": 1024, "item_id": tablet}))) == "approval"