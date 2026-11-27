import re
from functools import lru_cache
from pathlib import Path

from app.config import settings


POLICY_DIR = Path(__file__).resolve().parent.parent / "data" / "policies"


def load_chunks(policy_dir: Path = POLICY_DIR) -> list[dict]:
    """One chunk per numbered section, so every hit maps to a citable clause."""
    chunks = []
    for path in sorted(policy_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title, _, body = text.partition("\n")
        for i, section in enumerate(body.split("\n## ")[1:], start=1):
            heading, _, content = section.partition("\n")
            chunks.append(
                {
                    "id": f"{path.stem}-{i}",
                    "product": path.stem,
                    "document": title.lstrip("# ").strip(),
                    "section": heading.strip(),
                    "content": content.strip(),
                }
            )
    return chunks


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"\w+", text.lower()) if len(t) > 2}


def local_search(query: str, top: int = 3) -> list[dict]:
    # shortcut: plain term overlap for offline dev/tests; production path is Azure AI Search hybrid below
    q = _tokens(query)
    scored = [
        (len(q & _tokens(c["section"] + " " + c["content"])), c) for c in load_chunks()
    ]
    return [c for score, c in sorted(scored, key=lambda x: -x[0]) if score > 0][:top]


@lru_cache
def _embeddings():
    from langchain_openai import AzureOpenAIEmbeddings

    from app.azure_auth import openai_token_provider

    return AzureOpenAIEmbeddings(
        azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
        azure_deployment=settings.AZURE_OPENAI_EMBEDDING_DEPLOYMENT,
        api_version=settings.AZURE_OPENAI_API_VERSION,
        azure_ad_token_provider=openai_token_provider(),
    )


@lru_cache
def _search_client():
    from azure.search.documents import SearchClient

    from app.azure_auth import credential

    return SearchClient(settings.AZURE_SEARCH_ENDPOINT, settings.AZURE_SEARCH_INDEX, credential())


def azure_search(query: str, top: int = 3) -> list[dict]:
    """Hybrid search: BM25 + vector in one request, fused by Azure AI Search with RRF."""
    from azure.search.documents.models import VectorizedQuery

    vector = VectorizedQuery(
        vector=_embeddings().embed_query(query),
        k_nearest_neighbors=10,
        fields="content_vector",
    )
    results = _search_client().search(
        search_text=query,
        vector_queries=[vector],
        select=["id", "product", "document", "section", "content"],
        top=top,
    )
    return [{k: r[k] for k in ("id", "product", "document", "section", "content")} for r in results]


def search_policy_terms(query: str, top: int = 3) -> list[dict]:
    if settings.AZURE_SEARCH_ENDPOINT:
        return azure_search(query, top)
    return local_search(query, top)
