from langchain.messages import HumanMessage

from support_agent.graph import graph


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
                message.pretty_print()
            printed = len(state["messages"])

        history = state["messages"]


if __name__ == "__main__":
    main()