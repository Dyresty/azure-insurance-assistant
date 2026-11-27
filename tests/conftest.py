import os

# Tests always run offline: local search and in-memory store, never a real Azure resource.
for var in ("AZURE_OPENAI_ENDPOINT", "AZURE_SEARCH_ENDPOINT", "AZURE_TABLES_ENDPOINT", "APPLICATIONINSIGHTS_CONNECTION_STRING"):
    os.environ[var] = ""
