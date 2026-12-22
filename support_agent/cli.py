from langchain.messages import AIMessage, HumanMessage, ToolMessage

import sys
import uuid

from support_agent.db import get_checkpointer
from langgraph.errors import GraphRecursionError

from support_agent.graph import build_graph, make_config
from langgraph.types import Command

from langchain_core.tracers.langchain import wait_for_all_tracers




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

        config = make_config(thread_id)
        try:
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
        except GraphRecursionError:
            print("Agent: Sorry, this is taking longer than it should. I'm passing you to a human colleague.")
            thread_id = str(uuid.uuid4())
            print(f"  (step limit reached, new thread: {thread_id})")
    wait_for_all_tracers()   


if __name__ == "__main__":
    main()