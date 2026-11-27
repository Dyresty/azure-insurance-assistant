from functools import lru_cache
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from app.config import settings
from app.tools import TOOLS


SYSTEM_PROMPT = """Du bist der Self-Service-Assistent der Musterversicherung AG (fiktiver Demo-Versicherer).
Antworte in der Sprache des Kunden.

Regeln:
- Fragen zu Leistungen, Ausschlüssen, Selbstbeteiligung oder Pflichten: immer zuerst search_policy_terms nutzen.
  Nenne bei jeder Aussage Dokument und Abschnitt, z. B. (Hausrat HR-2026, Abschnitt 3).
- Beantworte nur, was die Bedingungen hergeben. Wenn sie es nicht regeln, sag das und verweise an einen Sachbearbeiter.
- Schadenmeldung: Versicherungsnummer, Schadenart, Datum und Beschreibung erfragen, mit get_policy prüfen,
  die Angaben zusammenfassen und erst nach ausdrücklicher Bestätigung file_claim aufrufen.
- Frage nie nach Bankdaten, Passwörtern oder Gesundheitsdaten.
- Kurze, klare Antworten."""


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


def build_llm():
    if settings.AZURE_OPENAI_ENDPOINT:
        from langchain_openai import AzureChatOpenAI

        from app.azure_auth import openai_token_provider

        return AzureChatOpenAI(
            azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
            azure_deployment=settings.AZURE_OPENAI_CHAT_DEPLOYMENT,
            api_version=settings.AZURE_OPENAI_API_VERSION,
            azure_ad_token_provider=openai_token_provider(),
            temperature=0,
        )
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(base_url=settings.LLM_BASE_URL, model=settings.LLM_MODEL, api_key="local", temperature=0)


def build_agent_graph(llm, tools):
    """START -> agent --(tool calls?)--> tools -> agent -> ... -> END"""
    llm_with_tools = llm.bind_tools(tools)

    async def call_model(state: AgentState) -> dict:
        response = await llm_with_tools.ainvoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [response]}

    def route_after_model(state: AgentState) -> str:
        return "tools" if getattr(state["messages"][-1], "tool_calls", None) else END

    graph = StateGraph(AgentState)
    graph.add_node("agent", call_model)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_model, ["tools", END])
    graph.add_edge("tools", "agent")
    return graph.compile()


@lru_cache
def get_agent():
    return build_agent_graph(build_llm(), [tool(f) for f in TOOLS])
