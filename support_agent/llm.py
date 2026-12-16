import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()


def get_model() -> ChatOpenAI:
    return ChatOpenAI(
        model=os.environ["LLM_MODEL"],
        use_responses_api=True,
        reasoning_effort=os.getenv("LLM_REASONING_EFFORT", "low"),
        timeout=60,
        max_retries=2,
    )