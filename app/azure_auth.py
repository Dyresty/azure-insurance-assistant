from functools import lru_cache

from azure.identity import DefaultAzureCredential, get_bearer_token_provider

from app.config import settings


@lru_cache
def credential() -> DefaultAzureCredential:
    """
    Keyless auth everywhere: managed identity in Azure, `az login` on a laptop.
    No API keys or connection strings with secrets are stored anywhere.
    """
    return DefaultAzureCredential(managed_identity_client_id=settings.AZURE_CLIENT_ID)


def openai_token_provider():
    return get_bearer_token_provider(
        credential(), "https://cognitiveservices.azure.com/.default"
    )
