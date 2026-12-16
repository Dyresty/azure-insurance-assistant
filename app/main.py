import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from langchain_core.messages import AIMessage, HumanMessage
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from app.agent import get_agent
from app.config import settings
from app.privacy import redact
from app.ratelimit import RateLimiter, rate_limit_dependency
from app.tools import search_policy_terms


if settings.APPLICATIONINSIGHTS_CONNECTION_STRING:
    from azure.monitor.opentelemetry import configure_azure_monitor

    configure_azure_monitor(logger_name="assistant")

log = logging.getLogger("assistant")
log.setLevel(logging.INFO)

# Read-only MCP server: other agents can query the terms; claims stay behind the chat flow.
# host="0.0.0.0" keeps DNS-rebinding checks from rejecting the public Container Apps hostname.
mcp = FastMCP("musterversicherung-terms", host="0.0.0.0", stateless_http=True, streamable_http_path="/")
mcp.add_tool(search_policy_terms)


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Insurance Self-Service Assistant", lifespan=lifespan)
app.mount("/mcp", mcp.streamable_http_app())


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    # Stateless: the client sends the history, so any replica can answer.
    messages: list[ChatMessage] = Field(min_length=1, max_length=30)


class ChatResponse(BaseModel):
    answer: str
    tools_used: list[str]


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/")
def chat_ui() -> FileResponse:
    return FileResponse(Path(__file__).parent / "static" / "index.html")


chat_limiter = RateLimiter(settings.CHAT_RATE_LIMIT_PER_MINUTE or 10**9)
daily_limiter = RateLimiter(settings.CHAT_DAILY_LIMIT or 10**9, window_seconds=86400)


@app.post(
    "/chat",
    response_model=ChatResponse,
    dependencies=[Depends(rate_limit_dependency(chat_limiter, daily_limiter))],
)
async def chat(request: ChatRequest) -> ChatResponse:
    history = [
        HumanMessage(m.content) if m.role == "user" else AIMessage(m.content) for m in request.messages
    ]
    try:
        result = await get_agent().ainvoke(
            {"messages": history}, {"recursion_limit": settings.AGENT_MAX_STEPS * 2 + 1}
        )
    except Exception:
        log.exception("agent failed")
        raise HTTPException(status_code=502, detail="Assistant is unavailable, please try again.")

    new_messages = result["messages"][len(history):]
    tools_used = [c["name"] for m in new_messages for c in (getattr(m, "tool_calls", None) or [])]
    answer = new_messages[-1].content
    log.info(
        "chat turn",
        extra={"question": redact(request.messages[-1].content), "tools": ",".join(tools_used)},
    )
    return ChatResponse(answer=answer, tools_used=tools_used)
