import json
import operator
from typing import Annotated, Literal, TypedDict

from langchain.messages import AnyMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from support_agent.llm import get_model
from support_agent.tools import find_customer

SYSTEM_PROMPT = "You are a friendly customer support agent for Kleinkram Shop. Keep answers short."

TOOLS = [find_customer]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}

class State(TypedDict):
    messages: Annotated[list[AnyMessage], operator.add]


model = get_model().bind_tools(TOOLS)


def agent(state: State) -> dict:
    response = model.invoke([SystemMessage(content=SYSTEM_PROMPT)] + state["messages"])
    return {"messages": [response]}



def tools(state: State) -> dict:
    results = []
    for call in state["messages"][-1].tool_calls:
        output = TOOLS_BY_NAME[call["name"]].invoke(call["args"])
        results.append(
            ToolMessage(content=json.dumps(output, default=str), tool_call_id=call["id"])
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


