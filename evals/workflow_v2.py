import json
import re
from typing import Literal

from langchain.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from support_agent.db import get_connection
from support_agent.graph import pending_refunds
from support_agent.llm import get_model
from support_agent.policy import check_cancel, check_change_address, check_return
from support_agent.tools import cancel_order, change_address, find_customer, get_order, return_item

import uuid

from langsmith import traceable

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


class Change(BaseModel):
    action: Literal["cancel", "return", "change_address", "other"] = Field(
        description="'other' = anything that is not exactly a cancellation, a return or an address change"
    )
    order_id: int | None = Field(None, description="Empty if several orders could be meant")
    item_id: int | None = Field(None, description="Only for a return. Empty if unclear")
    new_address: str | None = Field(None, description="Only for change_address")


class Form(BaseModel):
    changes: list[Change] = Field(description="Every change the customer currently wants and that is not done yet")
    confirmed: bool = Field(
        description="True only if the last customer message agrees to the shop's last proposal "
        "without changing or adding anything"
    )


EXTRACT_PROMPT = """Fill in the form from this support chat of an online shop.
Match what the customer describes to the orders and items listed. Never guess between several matches.
Questions are not changes. If the customer changed their mind, only the latest wish counts."""

UNSUPPORTED = (
    "I can only cancel whole orders, return whole order lines and change shipping addresses. "
    "Anything else, such as exchanges or discounts, isn't possible."
)
INFO = (
    "If a cancellation or return is possible, you get back exactly the amount shown. "
    "If you'd like to change something, just tell me what."
)


class WorkflowV2System:
    """Fixed pipeline: identify, fill the form, check the rules, propose, wait for yes, execute."""

    def __init__(self, approve: bool):
        self.approve = approve
        self.extractor = get_model().with_structured_output(Form, include_raw=True)
        self.history: list[str] = []
        self.customer: dict | None = None
        self.orders: list[dict] = []
        self.pending: list[tuple] = []
        self.usage = {"model_calls": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0}
        self.thread_id = str(uuid.uuid4())     


    @traceable(name="workflow turn")          
    def turn(self, text: str) -> tuple[str, int]:
        self.history.append(f"Customer: {text}")
        reply, approvals = self._handle(text)
        self.history.append(f"Shop: {reply}")
        return reply, approvals

    def _handle(self, text: str) -> tuple[str, int]:
        if self.customer is None:
            emails = EMAIL.findall(text)
            if not emails:
                return "Happy to help! What is the email address of your account?", 0
            customer = self._call(find_customer, {"email": emails[-1]})
            if "error" in customer:
                return f"{customer['error']}. Could you check the address?", 0
            self.customer = customer
            self._load_orders()

        form = self._extract()
        if self.pending and form.confirmed:
            return self._execute()

        self.pending = []
        if not form.changes:
            return f"These are your orders:\n{self._summary()}\n{INFO}", 0

        messages = []
        for change in form.changes:
            step, message = self._plan(change)
            if step:
                self.pending.append(step)
            else:
                messages.append(message)
        if self.pending:
            steps = "; ".join(description for _, _, description in self.pending)
            messages.append(f"I can do this for you: {steps}. Shall I go ahead?")
        return "\n".join(messages), 0

    def _plan(self, change: Change) -> tuple[tuple | None, str]:
        if change.action == "other":
            return None, UNSUPPORTED
        order = next((o for o in self.orders if o["id"] == change.order_id), None)
        if order is None:
            return None, f"Which of your orders do you mean?\n{self._summary()}"

        args = {"order_id": order["id"]}
        with get_connection() as conn:
            if change.action == "cancel":
                error = check_cancel(conn, self.customer["id"], order["id"])
                step = (cancel_order, args, f"cancel order {order['id']} (refund {order['order_total']})")
            elif change.action == "change_address":
                error = check_change_address(conn, self.customer["id"], order["id"])
                if not error and not change.new_address:
                    return None, f"What is the new address for order {order['id']}?"
                args["new_address"] = change.new_address
                step = (change_address, args, f"send order {order['id']} to {change.new_address}")
            else:
                item = next((i for i in order["items"] if i["item_id"] == change.item_id), None)
                if item is None:
                    return None, f"Which item of order {order['id']} would you like to return?\n{self._summary()}"
                error = check_return(conn, self.customer["id"], order["id"], item["item_id"])
                args["item_id"] = item["item_id"]
                step = (return_item, args, f"return {item['product']} (refund {item['line_total']})")
        return (None, f"Sorry, that isn't possible. {error}") if error else (step, "")

    def _execute(self) -> tuple[str, int]:
        customer_id = self.customer["id"]
        lines, approvals = [], 0
        for tool, args, description in self.pending:
            call = AIMessage(content="", tool_calls=[{"name": tool.name, "args": args, "id": "workflow"}])
            if pending_refunds({"customer_id": customer_id, "messages": [call]}):
                approvals += 1
                if not self.approve:
                    lines.append(f"A human agent declined this, nothing was changed: {description}.")
                    continue
            result = self._call(tool, {**args, "customer_id": customer_id})
            lines.append(f"Not possible: {result['error']}" if "error" in result else f"Done: {description}.")
        self.pending = []
        self._load_orders()
        return "\n".join(lines) + "\nIs there anything else?", approvals

    def _extract(self) -> Form:
        orders = json.dumps(self.orders, default=str, ensure_ascii=False)
        chat = "\n".join(self.history)
        out = self.extractor.invoke(
            [SystemMessage(content=EXTRACT_PROMPT), HumanMessage(content=f"Orders:\n{orders}\n\nChat:\n{chat}")]
        )
        usage = out["raw"].usage_metadata or {}
        self.usage["model_calls"] += 1
        self.usage["input_tokens"] += usage.get("input_tokens", 0)
        self.usage["output_tokens"] += usage.get("output_tokens", 0)
        return out["parsed"] or Form(changes=[], confirmed=False)

    def _load_orders(self) -> None:
        customer_id = self.customer["id"]
        self.orders = [
            self._call(get_order, {"order_id": o["id"], "customer_id": customer_id})
            for o in self.customer["orders"]
        ]

    def _summary(self) -> str:
        return "\n".join(
            f"- Order {o['id']} ({o['status']}): "
            + ", ".join(
                f"{i['quantity']}x {i['product']} ({i['line_total']}{', already returned' if i['returned'] else ''})"
                for i in o["items"]
            )
            for o in self.orders
        )

    def _call(self, tool, args: dict) -> dict:
        self.usage["tool_calls"] += 1
        return tool.invoke(args)

    def stats(self) -> dict:
        return self.usage