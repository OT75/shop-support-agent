import uuid

from langchain.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from support_agent.graph import build_graph, make_config
from langsmith import traceable

def usage_of(messages) -> dict:
    stats = {"model_calls": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0}
    for m in messages:
        if isinstance(m, AIMessage):
            usage = m.usage_metadata or {}
            stats["model_calls"] += 1
            stats["tool_calls"] += len(m.tool_calls)
            stats["input_tokens"] += usage.get("input_tokens", 0)
            stats["output_tokens"] += usage.get("output_tokens", 0)
    return stats


class AgentSystem:
    """The real agent: your LangGraph graph with a fresh in-memory thread."""

    def __init__(self, approve: bool):
        self.graph = build_graph(InMemorySaver())
        self.thread_id = str(uuid.uuid4())
        self.config = make_config(self.thread_id)
        self.approve = approve

    @traceable(name="agent turn")
    def turn(self, text: str) -> tuple[str, int]:
        result = self.graph.invoke({"messages": [HumanMessage(content=text)]}, self.config)
        approvals = 0
        while "__interrupt__" in result:
            approvals += 1
            decision = "approve" if self.approve else "reject"
            result = self.graph.invoke(Command(resume=decision), self.config)
        return result["messages"][-1].text, approvals

    def stats(self) -> dict:
        return usage_of(self.graph.get_state(self.config).values["messages"])


class NoopSystem:
    """Baseline: never does anything. Shows what 'doing nothing' scores."""

    def __init__(self, approve: bool):
        pass

    def turn(self, text: str) -> tuple[str, int]:
        return "Sorry, I can't help with that. Please contact our support team.", 0

    def stats(self) -> dict:
        return {"model_calls": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0}