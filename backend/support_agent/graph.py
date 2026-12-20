import json
from typing import Literal

from langchain.messages import SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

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
)


TOOLS = [find_customer, get_order, calculate_refund, cancel_order, change_address, return_item]

TOOLS_BY_NAME = {t.name: t for t in TOOLS}

model = get_model().bind_tools(TOOLS)


def agent(state: State) -> dict:
    response = model.invoke([SystemMessage(content=build_system_prompt())] + state["messages"])
    return {"messages": [response]}



def tools(state: State) -> dict:
    update = {"messages": []}
    for call in state["messages"][-1].tool_calls:
        output = TOOLS_BY_NAME[call["name"]].invoke(call["args"])
        update["messages"].append(
            ToolMessage(
                content=json.dumps(output, default=str, ensure_ascii=False),
                tool_call_id=call["id"],
            )
        )
        if call["name"] == "find_customer" and "id" in output:
            update["customer_id"] = output["id"]
    return update


def route(state: State) -> Literal["tools", END]:
    if state["messages"][-1].tool_calls:
        return "tools"
    return END


def build_graph(checkpointer=None):
    builder = StateGraph(State)
    builder.add_node("agent", agent)
    builder.add_node("tools", tools)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", route, ["tools", END])
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)


graph = build_graph()


