import uuid
from datetime import datetime, timezone
from functools import lru_cache

from app.config import settings


# Fictitious demo customers. Seeded into Azure Table Storage by scripts/seed_tables.py.
DEMO_POLICIES = [
    {"policy_number": "MV-100001", "holder": "Max Mustermann", "product": "hausrat", "tariff": "Komfort", "sum_insured_eur": 60000},
    {"policy_number": "MV-100002", "holder": "Erika Musterfrau", "product": "kfz", "tariff": "Vollkasko", "sum_insured_eur": 0},
    {"policy_number": "MV-100003", "holder": "Max Mustermann", "product": "haftpflicht", "tariff": "Basis", "sum_insured_eur": 10000000},
]


def _new_claim(policy_number: str, claim_type: str, incident_date: str, description: str) -> dict:
    return {
        "claim_id": "CL-" + uuid.uuid4().hex[:8].upper(),
        "policy_number": policy_number,
        "claim_type": claim_type,
        "incident_date": incident_date,
        "description": description,
        "status": "eingegangen",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


class MemoryStore:
    def __init__(self):
        self.policies = {p["policy_number"]: dict(p) for p in DEMO_POLICIES}
        self.claims: dict[str, dict] = {}

    def get_policy(self, policy_number: str) -> dict | None:
        return self.policies.get(policy_number)

    def add_claim(self, policy_number: str, claim_type: str, incident_date: str, description: str) -> dict:
        claim = _new_claim(policy_number, claim_type, incident_date, description)
        self.claims[claim["claim_id"]] = claim
        return claim

    def get_claim(self, policy_number: str, claim_id: str) -> dict | None:
        claim = self.claims.get(claim_id)
        return claim if claim and claim["policy_number"] == policy_number else None


class TableStore:
    """Azure Table Storage, accessed with the app's managed identity (no account keys)."""

    def __init__(self):
        from azure.data.tables import TableServiceClient

        from app.azure_auth import credential

        service = TableServiceClient(endpoint=settings.AZURE_TABLES_ENDPOINT, credential=credential())
        self.policies = service.get_table_client("policies")
        self.claims = service.get_table_client("claims")

    @staticmethod
    def _plain(entity) -> dict:
        return {k: v for k, v in entity.items() if k not in ("PartitionKey", "RowKey")}

    def get_policy(self, policy_number: str) -> dict | None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return self._plain(self.policies.get_entity("policy", policy_number))
        except ResourceNotFoundError:
            return None

    def add_claim(self, policy_number: str, claim_type: str, incident_date: str, description: str) -> dict:
        claim = _new_claim(policy_number, claim_type, incident_date, description)
        self.claims.create_entity({"PartitionKey": policy_number, "RowKey": claim["claim_id"], **claim})
        return claim

    def get_claim(self, policy_number: str, claim_id: str) -> dict | None:
        from azure.core.exceptions import ResourceNotFoundError

        # Partition = policy number, so a claim is only found together with its own policy.
        try:
            return self._plain(self.claims.get_entity(policy_number, claim_id))
        except ResourceNotFoundError:
            return None


@lru_cache
def get_store():
    return TableStore() if settings.AZURE_TABLES_ENDPOINT else MemoryStore()
