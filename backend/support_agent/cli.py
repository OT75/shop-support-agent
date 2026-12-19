from langchain.messages import AIMessage, HumanMessage, ToolMessage

from support_agent.graph import graph


def show(message) -> None:
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            print(f"  → tool call: {call['name']}({call['args']})")
        if message.text:
            print(f"Agent: {message.text}")
    elif isinstance(message, ToolMessage):
        print(f"  ← tool result: {message.content}")

def main() -> None:
    history = []
    print("Kleinkram support. Type 'quit' to exit.")
    while True:
        text = input("\nYou: ").strip()
        if text.lower() in {"quit", "exit"}:
            break

        history.append(HumanMessage(content=text))
        printed = len(history)

        for state in graph.stream({"messages": history}, stream_mode="values"):
            for message in state["messages"][printed:]:
                show(message)
            printed = len(state["messages"])

        history = state["messages"]


if __name__ == "__main__":
    main()