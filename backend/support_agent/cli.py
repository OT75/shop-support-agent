from langchain.messages import AIMessage, HumanMessage, ToolMessage

import sys
import uuid

from support_agent.db import get_checkpointer
from support_agent.graph import build_graph

def show(message) -> None:
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            print(f"  → tool call: {call['name']}({call['args']})")
        if message.text:
            print(f"Agent: {message.text}")
    elif isinstance(message, ToolMessage):
        print(f"  ← tool result: {message.content}")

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
        for update in graph.stream(
            {"messages": [HumanMessage(content=text)]}, config, stream_mode="updates"
        ):
            for node_output in update.values():
                for message in node_output.get("messages", []):
                    show(message)


if __name__ == "__main__":
    main()