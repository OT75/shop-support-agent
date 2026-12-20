from langchain.messages import AIMessage, HumanMessage, ToolMessage

import sys
import uuid

from support_agent.db import get_checkpointer
from support_agent.graph import build_graph

from langgraph.types import Command

def show(message) -> None:
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            print(f"  → tool call: {call['name']}({call['args']})")
        if message.text:
            print(f"Agent: {message.text}")
    elif isinstance(message, ToolMessage):
        print(f"  ← tool result: {message.content}")


def run(graph, payload, config) -> dict | None:
    for update in graph.stream(payload, config, stream_mode="updates"):
        for node, output in update.items():
            if node == "__interrupt__":
                return output[0].value
            for message in (output or {}).get("messages", []):
                show(message)
    return None


    

def main() -> None:
    graph = build_graph(get_checkpointer())
    thread_id = sys.argv[1] if len(sys.argv) > 1 else str(uuid.uuid4())
    print(f"Kleinkram support. Thread: {thread_id}")
    print("Type '/new' for a new conversation, 'quit' to exit.")

    while True:
        text = input("\nYou: ").strip()
        if text.lower() in {"quit", "exit"}:
            break
        if text == "/new":
            thread_id = str(uuid.uuid4())
            print(f"New thread: {thread_id}")
            continue

        config = {"configurable": {"thread_id": thread_id}}
        pending = run(graph, {"messages": [HumanMessage(content=text)]}, config)
        while pending:
            for r in pending["refunds"]:
                print(
                    f"  ⏸ APPROVAL NEEDED: {r['tool']} {r['args']} → refund {r['refund']} "
                    f"(customer {pending['customer_id']})"
                )
            answer = input("  Approve? [y/n]: ").strip().lower()
            decision = "approve" if answer == "y" else "reject"
            pending = run(graph, Command(resume=decision), config)


if __name__ == "__main__":
    main()