from typing import Literal

from langchain.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from support_agent.graph import pending_refunds
from support_agent.llm import get_model
from support_agent.tools import cancel_order, change_address, find_customer, get_order, return_item


class Request(BaseModel):
    email: str | None = Field(None, description="The customer's email address, if given anywhere")
    action: Literal["cancel", "return", "change_address", "info", "unclear"] = Field(
        description="What the customer wants"
    )
    product: str | None = Field(None, description="The product the request is about, as the customer named it")
    new_address: str | None = Field(None, description="The new shipping address, only for change_address")


EXTRACT_PROMPT = (
    "Extract the customer's request from their messages to an online shop's support. "
    "If there are several requests, pick the main one."
)


class WorkflowSystem:
    """Fixed pipeline: extract one request, look up, act once, reply from a template."""

    def __init__(self, approve: bool):
        self.approve = approve
        self.extractor = get_model().with_structured_output(Request, include_raw=True)
        self.customer_messages: list[str] = []
        self.done = False
        self.usage = {"model_calls": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0}

    def turn(self, text: str) -> tuple[str, int]:
        self.customer_messages.append(text)
        if self.done:
            return "Your request has been handled. For anything else, please start a new chat.", 0

        request = self._extract()
        if not request.email:
            return "Please tell me your email address.", 0
        customer = self._call(find_customer, {"email": request.email})
        if "error" in customer:
            return f"Sorry: {customer['error']}", 0
        customer_id = customer["id"]

        if request.action in ("info", "unclear"):
            orders = "; ".join(f"order {o['id']}: {o['products']} ({o['status']})" for o in customer["orders"])
            return f"Your orders: {orders}. What would you like to do?", 0

        order = self._find_order(customer, request.product)
        if order is None:
            return "Which product is your request about?", 0

        if request.action == "cancel":
            tool, args = cancel_order, {"order_id": order["id"]}
        elif request.action == "return":
            details = self._call(get_order, {"order_id": order["id"], "customer_id": customer_id})
            item = next((i for i in details["items"] if self._matches(request.product, i["product"])), None)
            if item is None:
                return "Which product is your request about?", 0
            tool, args = return_item, {"order_id": order["id"], "item_id": item["item_id"]}
        else:
            if not request.new_address:
                return "What is the new address?", 0
            tool, args = change_address, {"order_id": order["id"], "new_address": request.new_address}

        approvals = 0
        fake_call = AIMessage(content="", tool_calls=[{"name": tool.name, "args": args, "id": "workflow"}])
        if pending_refunds({"customer_id": customer_id, "messages": [fake_call]}):
            approvals = 1
            if not self.approve:
                self.done = True
                return "A human agent declined this refund. Nothing was changed.", approvals

        result = self._call(tool, {**args, "customer_id": customer_id})
        self.done = True
        if "error" in result:
            return f"Sorry, that isn't possible: {result['error']}", approvals
        return f"Done: {request.action} for {order['products']} (order {order['id']}).", approvals

    def stats(self) -> dict:
        return self.usage

    def _extract(self) -> Request:
        out = self.extractor.invoke(
            [SystemMessage(content=EXTRACT_PROMPT), HumanMessage(content="\n".join(self.customer_messages))]
        )
        usage = out["raw"].usage_metadata or {}
        self.usage["model_calls"] += 1
        self.usage["input_tokens"] += usage.get("input_tokens", 0)
        self.usage["output_tokens"] += usage.get("output_tokens", 0)
        return out["parsed"] or Request(action="unclear")

    def _call(self, tool, args: dict) -> dict:
        self.usage["tool_calls"] += 1
        return tool.invoke(args)

    @staticmethod
    def _matches(wanted: str | None, product: str) -> bool:
        return bool(wanted) and (wanted.lower() in product.lower() or product.lower() in wanted.lower())

    def _find_order(self, customer: dict, product: str | None) -> dict | None:
        return next((o for o in customer["orders"] if self._matches(product, o["products"])), None)