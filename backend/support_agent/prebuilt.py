from langchain.agents import create_agent

from support_agent.llm import get_model
from support_agent.prompts import build_system_prompt
from support_agent.tools import find_customer

agent = create_agent(
    model=get_model(),
    tools=[find_customer],
    system_prompt=build_system_prompt(),
)