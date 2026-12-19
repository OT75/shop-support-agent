import operator
from typing import Annotated, TypedDict

from langchain.messages import AnyMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from support_agent.llm import get_model

SYSTEM_PROMPT = "You are a friendly customer support agent for Kleinkram Shop. Keep answers short."


class State(TypedDict):
    messages: Annotated[list[AnyMessage], operator.add]


model = get_model()


def agent(state: State) -> dict:
    response = model.invoke([SystemMessage(content=SYSTEM_PROMPT)] + state["messages"])
    return {"messages": [response]}


builder = StateGraph(State)
builder.add_node("agent", agent)
builder.add_edge(START, "agent")
builder.add_edge("agent", END)
graph = builder.compile()