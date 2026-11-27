from datetime import date
from typing import Literal

from app.search import search_policy_terms as _search
from app.store import get_store


ClaimType = Literal["einbruch", "leitungswasser", "sturm", "fahrraddiebstahl", "unfall", "glasbruch", "wildunfall", "haftpflicht", "sonstiges"]


def search_policy_terms(query: str) -> list[dict]:
    """Search the insurance terms and conditions (Hausrat, Kfz, Haftpflicht). Returns clauses with document and section for citation."""
    return _search(query)


def get_policy(policy_number: str) -> dict:
    """Look up a customer's policy (product, tariff, sum insured) by policy number, e.g. MV-100001."""
    return get_store().get_policy(policy_number.strip().upper()) or {"error": "Policy not found."}


def file_claim(policy_number: str, claim_type: ClaimType, incident_date: str, description: str) -> dict:
    """File a new insurance claim. incident_date as YYYY-MM-DD. Only call after the customer confirmed all details."""
    policy_number = policy_number.strip().upper()
    if not get_store().get_policy(policy_number):
        return {"error": "Policy not found."}
    try:
        incident = date.fromisoformat(incident_date)
    except ValueError:
        return {"error": "incident_date must be YYYY-MM-DD."}
    if incident > date.today():
        return {"error": "incident_date lies in the future."}
    if not 10 <= len(description.strip()) <= 2000:
        return {"error": "description must be 10-2000 characters."}
    return get_store().add_claim(policy_number, claim_type, incident.isoformat(), description.strip())


def get_claim_status(policy_number: str, claim_id: str) -> dict:
    """Get the status of a claim. Needs both the policy number and the claim id."""
    claim = get_store().get_claim(policy_number.strip().upper(), claim_id.strip().upper())
    return claim or {"error": "Claim not found for this policy."}


TOOLS = [search_policy_terms, get_policy, file_claim, get_claim_status]
