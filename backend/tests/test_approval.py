from langchain.messages import AIMessage

from support_agent.graph import pending_refunds, route
from support_agent.seed import seed
from support_agent.tools import get_order


def _state(*calls):
    tool_calls = [{"name": n, "args": a, "id": f"call_{i}"} for i, (n, a) in enumerate(calls)]
    return {"messages": [AIMessage(content="", tool_calls=tool_calls)]}


def _item_id(order_id, product):
    order = get_order.invoke({"order_id": order_id})
    return next(i["item_id"] for i in order["items"] if i["product"] == product)


def test_small_return_goes_straight_to_tools():
    seed()
    state = _state(("return_item", {"order_id": 1001, "item_id": _item_id(1001, "Wireless Mouse")}))
    assert route(state) == "tools"


def test_big_return_needs_approval():
    seed()
    item = _item_id(1005, "Noise-Cancelling Headphones")
    state = _state(("return_item", {"order_id": 1005, "item_id": item}))
    assert route(state) == "approval"
    assert pending_refunds(state)[0]["refund"] == "€179.00"


def test_big_cancel_needs_approval():
    seed()
    assert route(_state(("cancel_order", {"order_id": 1020}))) == "approval"


def test_reading_a_big_order_never_needs_approval():
    seed()
    assert route(_state(("get_order", {"order_id": 1005}))) == "tools"


def test_mixed_tablet_order():
    seed()
    tablet = _item_id(1024, "Tablet")
    case = _item_id(1024, "Tablet Case")
    assert route(_state(("return_item", {"order_id": 1024, "item_id": case}))) == "tools"
    assert route(_state(("return_item", {"order_id": 1024, "item_id": tablet}))) == "approval"