import sys

from support_agent.db import get_checkpointer
from support_agent.graph import build_graph

graph = build_graph(get_checkpointer())
config = {"configurable": {"thread_id": sys.argv[1]}}

for snap in reversed(list(graph.get_state_history(config))):
    messages = snap.values.get("messages", [])
    last = type(messages[-1]).__name__ if messages else "-"
    print(
        f"step {snap.metadata['step']:>2} | next={snap.next} | "
        f"{len(messages)} messages, last={last} | customer_id={snap.values.get('customer_id')}"
    )