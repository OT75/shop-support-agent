import json
from typing import Literal

from langchain.messages import SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from langgraph.types import Command, interrupt

from support_agent.db import get_connection
from support_agent.policy import check_cancel, check_return

from support_agent.llm import get_model
from support_agent.prompts import build_system_prompt
from support_agent.state import State

from support_agent.tools import (
    calculate_refund,
    cancel_order,
    change_address,
    find_customer,
    get_order,
    return_item,
    _eur, 
    refund_cents,
)


TOOLS = [find_customer, get_order, calculate_refund, cancel_order, change_address, return_item]

TOOLS_BY_NAME = {t.name: t for t in TOOLS}

APPROVAL_LIMIT_CENTS = 10_000
MAX_STEPS = 20


def make_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS}

def pending_refunds(state: State) -> list[dict]:
    customer_id = state.get("customer_id")
    refunds = []
    with get_connection() as conn:
        for call in state["messages"][-1].tool_calls:
            args = call["args"]
            order_id = args.get("order_id")
            if not isinstance(order_id, int):
                continue
            if call["name"] == "cancel_order":
                if check_cancel(conn, customer_id, order_id):
                    continue
                cents = refund_cents(order_id)
            elif call["name"] == "return_item":
                item_id = args.get("item_id")
                if not isinstance(item_id, int) or check_return(conn, customer_id, order_id, item_id):
                    continue
                cents = refund_cents(order_id, item_id)
            else:
                continue
            if cents > APPROVAL_LIMIT_CENTS:
                refunds.append(
                    {"tool": call["name"], "args": args, "refund": _eur(cents), "tool_call_id": call["id"]}
                )
    return refunds


model = get_model().bind_tools(TOOLS)


def agent(state: State) -> dict:
    response = model.invoke([SystemMessage(content=build_system_prompt())] + state["messages"])
    return {"messages": [response]}


def tools(state: State) -> dict:
    update = {"messages": []}
    customer_id = state.get("customer_id")

    for call in state["messages"][-1].tool_calls:
        tool = TOOLS_BY_NAME.get(call["name"])
        if tool is None:
            output = {"error": f"Unknown tool: {call['name']}"}
        else:
            try:
                output = tool.invoke({**call["args"], "customer_id": customer_id})
            except ValueError as e:
                output = {"error": f"Invalid arguments for {call['name']}: {e}"}

        update["messages"].append(
            ToolMessage(
                content=json.dumps(output, default=str, ensure_ascii=False),
                tool_call_id=call["id"],
            )
        )
        if call["name"] == "find_customer" and "id" in output:
            customer_id = output["id"]
            update["customer_id"] = customer_id
    return update


def approval(state: State) -> Command[Literal["tools", "agent"]]:
    refunds = pending_refunds(state)
    decision = interrupt({"customer_id": state.get("customer_id"), "refunds": refunds})

    if decision == "approve":
        return Command(goto="tools")

    rejected = {r["tool_call_id"] for r in refunds}
    messages = []
    for call in state["messages"][-1].tool_calls:
        reason = (
            "Rejected by a human agent: refunds over €100 need approval. Nothing was changed."
            if call["id"] in rejected
            else "Not executed, because a refund in the same request was rejected. Nothing was changed."
        )
        messages.append(
            ToolMessage(content=json.dumps({"error": reason}, ensure_ascii=False), tool_call_id=call["id"])
        )
    return Command(update={"messages": messages}, goto="agent")


def route(state: State) -> Literal["approval", "tools", END]:
    if not state["messages"][-1].tool_calls:
        return END
    if pending_refunds(state):
        return "approval"
    return "tools"


def build_graph(checkpointer=None):
    builder = StateGraph(State)
    builder.add_node("agent", agent)
    builder.add_node("tools", tools)
    builder.add_node("approval", approval)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", route, ["approval", "tools", END])
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)


graph = build_graph()


