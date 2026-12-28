from __future__ import annotations

import os
import math
from collections import defaultdict, deque
from contextlib import nullcontext
from datetime import datetime, timezone
from threading import Lock
from time import monotonic
from typing import Literal, TypedDict

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from langgraph.graph import END, START, StateGraph
from langsmith import traceable
from litellm import acompletion
from pydantic import BaseModel, Field

load_dotenv()


def positive_number(name: str, default: float) -> float:
    value = float(os.getenv(name, str(default)))
    if value <= 0 or not math.isfinite(value):
        raise ValueError(f"{name} must be a positive finite number")
    return value


MODELS = [m.strip() for m in os.getenv(
    "CHAT_MODELS", "openai/gpt-4o-mini"
).split(",") if m.strip()]
if not MODELS:
    raise ValueError("CHAT_MODELS must contain at least one model")
MAX_OUTPUT = int(positive_number("MAX_OUTPUT_TOKENS", 1024))
MAX_INPUT = int(positive_number("MAX_INPUT_BYTES", 24000))
RATE = int(positive_number("REQUESTS_PER_MINUTE", 20))
DAILY_BUDGET = positive_number("DAILY_BUDGET_USD", 5)
DAILY_TOKENS = int(positive_number("DAILY_TOKEN_BUDGET", 100000))
INPUT_PRICE = positive_number("INPUT_USD_PER_MILLION", 10)
OUTPUT_PRICE = positive_number("OUTPUT_USD_PER_MILLION", 30)

app = FastAPI(title="Question Answer Bot")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("FRONTEND_ORIGINS", "http://localhost:5173").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# Process-local limits reset on restart. Run one worker for shared accounting.
lock = Lock()
requests: dict[str, deque[float]] = defaultdict(deque)
spend: dict[str, float] = {}
tokens: dict[str, int] = {}


def check_rate(client: str) -> None:
    now = monotonic()
    with lock:
        window = requests[client]
        while window and window[0] <= now - 60:
            window.popleft()
        if len(window) >= RATE:
            raise HTTPException(429, "Too many requests. Please try again shortly.")
        window.append(now)


def reserve(amount: float, token_count: int) -> str:
    day = datetime.now(timezone.utc).date().isoformat()
    with lock:
        if spend.get(day, 0) + amount > DAILY_BUDGET:
            raise HTTPException(429, "Daily model budget reached.")
        if tokens.get(day, 0) + token_count > DAILY_TOKENS:
            raise HTTPException(429, "Daily token budget reached.")
        spend[day] = spend.get(day, 0) + amount
        tokens[day] = tokens.get(day, 0) + token_count
    return day


def settle(day: str, cost_difference: float, token_difference: int) -> None:
    with lock:
        spend[day] = max(0, spend.get(day, 0) + cost_difference)
        tokens[day] = max(0, tokens.get(day, 0) + token_difference)


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12000)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=40)


class ChatResponse(BaseModel):
    answer: str


class ChatState(TypedDict):
    messages: list[dict[str, str]]
    answer: str


SYSTEM = "You are a helpful general-purpose assistant. Answer clearly in plain text."


@traceable(name="LiteLLM completion", run_type="llm")
async def complete(model: str, messages: list[dict[str, str]]):
    if os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"):
        from langfuse import get_client
        observation = get_client().start_as_current_observation(
            name="LiteLLM completion", as_type="generation", model=model, input=messages,
        )
    else:
        observation = nullcontext()
    with observation as generation:
        response = await acompletion(
            model=model, messages=messages, max_tokens=MAX_OUTPUT,
            timeout=45, num_retries=0,
        )
        if generation is not None:
            usage = response.usage
            details = {}
            if usage and usage.prompt_tokens is not None and usage.completion_tokens is not None:
                details = {"input": usage.prompt_tokens, "output": usage.completion_tokens}
            generation.update(output=response.choices[0].message.content, usage_details=details)
        return response


async def answer_node(state: ChatState) -> dict[str, str]:
    messages = [{"role": "system", "content": SYSTEM}, *state["messages"]]
    # UTF-8 bytes plus message overhead provide a conservative input estimate.
    input_bound = sum(len(m["content"].encode("utf-8")) + 32 for m in messages)
    if input_bound > MAX_INPUT:
        raise HTTPException(413, "Conversation is too long. Start a new chat.")
    estimated = (input_bound * INPUT_PRICE + MAX_OUTPUT * OUTPUT_PRICE) / 1_000_000
    reserved_tokens = input_bound + MAX_OUTPUT
    for model in MODELS:
        day = reserve(estimated, reserved_tokens)
        try:
            response = await complete(model, messages)
            answer = response.choices[0].message.content
            if not isinstance(answer, str) or not answer.strip():
                continue
            usage = response.usage
            if usage and usage.prompt_tokens is not None and usage.completion_tokens is not None:
                charged = (usage.prompt_tokens * INPUT_PRICE + usage.completion_tokens * OUTPUT_PRICE) / 1_000_000
                settle(day, charged - estimated,
                       usage.prompt_tokens + usage.completion_tokens - reserved_tokens)
            return {"answer": answer.strip()}
        except Exception:
            # Keep the reservation for failed calls because usage may be unknown.
            continue
    raise HTTPException(502, "All configured models failed. Please try again later.")


builder = StateGraph(ChatState)
builder.add_node("answer", answer_node)
builder.add_edge(START, "answer")
builder.add_edge("answer", END)
graph = builder.compile()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest, request: Request) -> ChatResponse:
    check_rate(request.client.host if request.client else "unknown")
    if body.messages[-1].role != "user":
        raise HTTPException(422, "The last message must be from the user.")
    callbacks = []
    if os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"):
        from langfuse.langchain import CallbackHandler
        callbacks.append(CallbackHandler())
    result = await graph.ainvoke(
        {"messages": [m.model_dump() for m in body.messages]},
        config={"callbacks": callbacks, "run_name": "text-chat"},
    )
    return ChatResponse(answer=result["answer"])
