import os

from langchain.messages import AIMessage, HumanMessage, SystemMessage

from support_agent.llm import get_model

from langsmith import tracing_context



DONE = "###DONE###"

CUSTOMER_PROMPT = """You are role-playing a customer of Kleinkram Shop, chatting with its support agent.

Your character and goal:
{persona}

Rules:
- Write short, natural chat messages. You are only the customer; never write the agent's part.
- Only give information the agent asks for, and only information from your character description.
- When the agent asks you to confirm an action that matches your goal, answer "yes".
- If the agent says something is not possible, accept it, unless your character says to push back.
- When your goal is done, or the agent has clearly said it can't be done and you have accepted that,
  reply with exactly: {done}
"""

CUSTOMER_MODEL = os.getenv("CUSTOMER_MODEL", "gpt-6-luna")
customer_model = get_model(CUSTOMER_MODEL)

def customer_reply(persona: str, transcript: list[tuple[str, str]]) -> tuple[str, dict]:
    messages = [SystemMessage(content=CUSTOMER_PROMPT.format(persona=persona, done=DONE))]
    for role, text in transcript:
        if role == "customer":
            messages.append(AIMessage(content=text))
        else:
            messages.append(HumanMessage(content=text))
    with tracing_context(enabled=False):
        reply = customer_model.invoke(messages)
    return reply.text.strip(), reply.usage_metadata or {}

    