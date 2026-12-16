import os

from dotenv import load_dotenv


load_dotenv()


class Settings:
    # Azure OpenAI. Empty endpoint -> fall back to any OpenAI-compatible server (e.g. Ollama) for local dev.
    AZURE_OPENAI_ENDPOINT: str = os.getenv("AZURE_OPENAI_ENDPOINT", "")
    AZURE_OPENAI_API_VERSION: str = os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21")
    AZURE_OPENAI_CHAT_DEPLOYMENT: str = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-4.1-mini")
    AZURE_OPENAI_EMBEDDING_DEPLOYMENT: str = os.getenv(
        "AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-small"
    )
    LLM_BASE_URL: str | None = os.getenv("LLM_BASE_URL") or None
    LLM_MODEL: str = os.getenv("LLM_MODEL", "qwen2.5:7b")

    # Azure AI Search. Empty -> local keyword search over data/policies.
    AZURE_SEARCH_ENDPOINT: str = os.getenv("AZURE_SEARCH_ENDPOINT", "")
    AZURE_SEARCH_INDEX: str = os.getenv("AZURE_SEARCH_INDEX", "policy-terms")

    # Azure Table Storage. Empty -> in-memory store.
    AZURE_TABLES_ENDPOINT: str = os.getenv("AZURE_TABLES_ENDPOINT", "")

    # Managed identity client id (user-assigned) inside Azure Container Apps
    AZURE_CLIENT_ID: str | None = os.getenv("AZURE_CLIENT_ID") or None

    APPLICATIONINSIGHTS_CONNECTION_STRING: str = os.getenv(
        "APPLICATIONINSIGHTS_CONNECTION_STRING", ""
    )

    # Requests per minute and client IP on /chat (0 disables the limit)
    CHAT_RATE_LIMIT_PER_MINUTE: int = int(os.getenv("CHAT_RATE_LIMIT_PER_MINUTE", "20"))
    CHAT_DAILY_LIMIT: int = int(os.getenv("CHAT_DAILY_LIMIT", "300"))

    AGENT_MAX_STEPS: int = int(os.getenv("AGENT_MAX_STEPS", "8"))


settings = Settings()
