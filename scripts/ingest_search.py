"""Create the Azure AI Search index and upload the policy clauses with embeddings.

Run after `az login` with an identity that has "Search Index Data Contributor" and
"Search Service Contributor" on the search service and "Cognitive Services OpenAI User" on Azure OpenAI:

    python -m scripts.ingest_search
"""

from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)

from app.azure_auth import credential
from app.config import settings
from app.search import _embeddings, load_chunks


EMBEDDING_DIMENSIONS = 1536  # text-embedding-3-small


def build_index() -> SearchIndex:
    return SearchIndex(
        name=settings.AZURE_SEARCH_INDEX,
        fields=[
            SimpleField(name="id", type=SearchFieldDataType.String, key=True),
            SimpleField(name="product", type=SearchFieldDataType.String, filterable=True),
            SearchableField(name="document", type=SearchFieldDataType.String),
            SearchableField(name="section", type=SearchFieldDataType.String),
            SearchableField(name="content", type=SearchFieldDataType.String, analyzer_name="de.microsoft"),
            SearchField(
                name="content_vector",
                type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                searchable=True,
                vector_search_dimensions=EMBEDDING_DIMENSIONS,
                vector_search_profile_name="default",
            ),
        ],
        vector_search=VectorSearch(
            algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
            profiles=[VectorSearchProfile(name="default", algorithm_configuration_name="hnsw")],
        ),
    )


def main():
    SearchIndexClient(settings.AZURE_SEARCH_ENDPOINT, credential()).create_or_update_index(build_index())

    chunks = load_chunks()
    vectors = _embeddings().embed_documents([f"{c['section']}\n{c['content']}" for c in chunks])
    docs = [{**c, "content_vector": v} for c, v in zip(chunks, vectors)]

    client = SearchClient(settings.AZURE_SEARCH_ENDPOINT, settings.AZURE_SEARCH_INDEX, credential())
    results = client.upload_documents(docs)
    failed = [r.key for r in results if not r.succeeded]
    if failed:
        raise SystemExit(f"Upload failed for: {failed}")
    print(f"Indexed {len(docs)} clauses into '{settings.AZURE_SEARCH_INDEX}'.")


if __name__ == "__main__":
    main()
