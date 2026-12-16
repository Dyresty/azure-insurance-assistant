import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

import app.main as main
from app.agent import build_agent_graph
from app.tools import TOOLS


# MCP session manager can start once per process, so all tests share one client.
@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


class ScriptedLLM(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def scripted_agent():
    llm = ScriptedLLM(
        responses=[
            AIMessage("", tool_calls=[{"name": "search_policy_terms", "args": {"query": "Fahrrad Diebstahl"}, "id": "c1"}]),
            AIMessage("Ja, mit eigenem Schloss (Hausrat HR-2026, Abschnitt 3)."),
        ]
    )
    return build_agent_graph(llm, [tool(f) for f in TOOLS])


def test_chat_runs_tool_loop(client, monkeypatch):
    monkeypatch.setattr(main, "get_agent", scripted_agent)
    res = client.post("/chat", json={"messages": [{"role": "user", "content": "Ist mein Fahrrad versichert?"}]})
    assert res.status_code == 200
    assert res.json() == {"answer": "Ja, mit eigenem Schloss (Hausrat HR-2026, Abschnitt 3).", "tools_used": ["search_policy_terms"]}


def test_chat_returns_429_when_limit_hit(client, monkeypatch):
    monkeypatch.setattr(main, "get_agent", scripted_agent)
    monkeypatch.setattr(main.chat_limiter, "limit", 0)
    res = client.post("/chat", json={"messages": [{"role": "user", "content": "Hallo"}]})
    assert res.status_code == 429


def test_chat_daily_limit_applies_across_clients(client, monkeypatch):
    monkeypatch.setattr(main, "get_agent", scripted_agent)
    monkeypatch.setattr(main.daily_limiter, "limit", 1)
    monkeypatch.setattr(main.daily_limiter, "hits", type(main.daily_limiter.hits)(main.daily_limiter.hits.default_factory))
    body = {"messages": [{"role": "user", "content": "Hallo"}]}
    assert client.post("/chat", json=body, headers={"x-forwarded-for": "1.1.1.1"}).status_code == 200
    res = client.post("/chat", json=body, headers={"x-forwarded-for": "2.2.2.2"})
    assert res.status_code == 429 and "daily limit" in res.json()["detail"]


def test_chat_validates_input(client):
    assert client.post("/chat", json={"messages": []}).status_code == 422
    assert client.post("/chat", json={"messages": [{"role": "system", "content": "x"}]}).status_code == 422


def test_health_and_ui(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert "Musterversicherung" in client.get("/").text


def test_mcp_lists_only_read_only_tool(client):
    headers = {"Accept": "application/json, text/event-stream", "Host": "assistant.example.azurecontainerapps.io"}
    res = client.post("/mcp/", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert res.status_code == 200
    assert '"name":"search_policy_terms"' in res.text.replace(" ", "")
    assert "file_claim" not in res.text
