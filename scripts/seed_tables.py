"""Create the Table Storage tables and load the fictitious demo policies.

    python -m scripts.seed_tables
"""

from azure.data.tables import TableServiceClient, UpdateMode

from app.azure_auth import credential
from app.config import settings
from app.store import DEMO_POLICIES


def main():
    service = TableServiceClient(endpoint=settings.AZURE_TABLES_ENDPOINT, credential=credential())
    for name in ("policies", "claims"):
        service.create_table_if_not_exists(name)
    policies = service.get_table_client("policies")
    for p in DEMO_POLICIES:
        policies.upsert_entity({"PartitionKey": "policy", "RowKey": p["policy_number"], **p}, mode=UpdateMode.REPLACE)
    print(f"Seeded {len(DEMO_POLICIES)} demo policies.")


if __name__ == "__main__":
    main()
