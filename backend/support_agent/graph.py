import json
import operator
from typing import Annotated, Literal, TypedDict

from langchain.messages import AnyMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from support_agent.llm import get_model
from support_agent.tools import find_customer
from support_agent.prompts import build_system_prompt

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

class State(TypedDict):
    messages: Annotated[list[AnyMessage], operator.add]


model = get_model().bind_tools(TOOLS)


def agent(state: State) -> dict:
    response = model.invoke([SystemMessage(content=build_system_prompt())] + state["messages"])
    return {"messages": [response]}



def tools(state: State) -> dict:
    results = []
    for call in state["messages"][-1].tool_calls:
        output = TOOLS_BY_NAME[call["name"]].invoke(call["args"])
        results.append(
            ToolMessage(content=json.dumps(output, default=str, ensure_ascii=False), tool_call_id=call["id"])
        )
    return {"messages": results}


def route(state: State) -> Literal["tools", END]:
    if state["messages"][-1].tool_calls:
        return "tools"
    return END


builder = StateGraph(State)
builder.add_node("agent", agent)
builder.add_node("tools", tools)
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", route, ["tools", END])
builder.add_edge("tools", "agent")
graph = builder.compile()


