from datetime import date, timedelta

import pytest

from app import store
from app.privacy import redact
from app.search import load_chunks
from app.tools import file_claim, get_claim_status, get_policy, search_policy_terms


@pytest.fixture(autouse=True)
def fresh_store():
    store.get_store.cache_clear()
    yield


def test_chunks_are_one_per_section():
    chunks = load_chunks()
    assert len(chunks) == 19
    assert {c["product"] for c in chunks} == {"hausrat", "kfz", "haftpflicht"}
    assert len({c["id"] for c in chunks}) == len(chunks)


def test_search_finds_bicycle_clause():
    hits = search_policy_terms("Fahrrad Diebstahl Schloss")
    assert hits[0]["id"] == "hausrat-3"


def test_get_policy_normalises_input():
    assert get_policy(" mv-100001 ")["product"] == "hausrat"
    assert "error" in get_policy("MV-999999")


def test_file_claim_and_status_roundtrip():
    claim = file_claim("MV-100001", "fahrraddiebstahl", "2026-11-20", "Fahrrad vor dem Bahnhof gestohlen, war abgeschlossen.")
    assert claim["status"] == "eingegangen"
    assert get_claim_status("MV-100001", claim["claim_id"].lower())["claim_id"] == claim["claim_id"]


def test_claim_not_visible_under_other_policy():
    claim = file_claim("MV-100001", "einbruch", "2026-11-20", "Einbruch in die Wohnung, Laptop gestohlen.")
    assert "error" in get_claim_status("MV-100002", claim["claim_id"])


@pytest.mark.parametrize(
    "policy, when, text",
    [
        ("MV-999999", "2026-11-20", "Gültige Beschreibung des Schadens."),
        ("MV-100001", "20.11.2026", "Gültige Beschreibung des Schadens."),
        ("MV-100001", (date.today() + timedelta(days=1)).isoformat(), "Gültige Beschreibung des Schadens."),
        ("MV-100001", "2026-11-20", "kurz"),
    ],
)
def test_file_claim_rejects_bad_input(policy, when, text):
    assert "error" in file_claim(policy, "sonstiges", when, text)


def test_redact_masks_personal_data():
    text = "IBAN DE89 3704 0044 0532 0130 00, Mail max@example.de, Tel +49 151 2345678, Police MV-100001"
    out = redact(text)
    assert out == "IBAN [IBAN], Mail [EMAIL], Tel [PHONE], Police MV-100001"
