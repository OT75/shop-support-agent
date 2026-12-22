import os
import secrets
import uuid
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from langchain.messages import HumanMessage
from langgraph.errors import GraphRecursionError
from langgraph.types import Command
from pydantic import BaseModel, Field

from support_agent.db import checkpointer_pool
from support_agent.graph import build_graph, make_config

HANDOFF = "Sorry, this is taking longer than it should. I'm passing you to a human colleague."


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    thread_id: uuid.UUID | None = Field(None, description="Leave empty to start a new conversation")


class ApproveRequest(BaseModel):
    thread_id: uuid.UUID
    decision: Literal["approve", "reject"]


class ChatResponse(BaseModel):
    thread_id: uuid.UUID
    reply: str | None = None
    pending_approval: dict | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not os.environ.get("STAFF_TOKEN"):
        raise RuntimeError("STAFF_TOKEN is missing. Set it in .env.")
    with checkpointer_pool() as checkpointer:
        app.state.graph = build_graph(checkpointer)
        yield


app = FastAPI(title="Shop Support Agent", lifespan=lifespan)


def require_staff(x_staff_token: Annotated[str, Header()]) -> None:
    if not secrets.compare_digest(x_staff_token.encode(), os.environ["STAFF_TOKEN"].encode()):
        raise HTTPException(403, "Only staff can approve refunds.")


def is_paused(graph, thread_id: uuid.UUID) -> bool:
    return bool(graph.get_state(make_config(str(thread_id))).interrupts)


def run_graph(graph, payload, thread_id: uuid.UUID) -> ChatResponse:
    try:
        result = graph.invoke(payload, make_config(str(thread_id)))
    except GraphRecursionError:
        return ChatResponse(thread_id=uuid.uuid4(), reply=HANDOFF)
    if "__interrupt__" in result:
        return ChatResponse(thread_id=thread_id, pending_approval=result["__interrupt__"][0].value)
    return ChatResponse(thread_id=thread_id, reply=result["messages"][-1].text)



@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/chat")
def chat(body: ChatRequest, request: Request) -> ChatResponse:
    graph = request.app.state.graph
    thread_id = body.thread_id or uuid.uuid4()
    if is_paused(graph, thread_id):
        raise HTTPException(409, "This conversation is waiting for a staff decision.")
    return run_graph(graph, {"messages": [HumanMessage(content=body.message)]}, thread_id)


@app.post("/approve", dependencies=[Depends(require_staff)])
def approve(body: ApproveRequest, request: Request) -> ChatResponse:
    graph = request.app.state.graph
    if not is_paused(graph, body.thread_id):
        raise HTTPException(409, "Nothing is waiting for approval in this conversation.")
    return run_graph(graph, Command(resume=body.decision), body.thread_id)