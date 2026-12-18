"""Agent-ready API contract ke tests.

Phase 4 ke AI agents inhi endpoints ko tools ke tor par istemal
kareinge, is liye key public endpoints ka OpenAPI summary, description,
response example aur typed schema hona lazmi hai — aur koi bhi 2xx
jawab bina schema ke nahi hona chahiye (204 ke ilawa).
"""

from main import app
from models import EmergencyContact

# Woh endpoints jo kal agent tools baneinge: (path, method)
KEY_ENDPOINTS = [
    ("/destinations", "get"),
    ("/destinations/{slug}", "get"),
    ("/routes", "get"),
    ("/routes/{slug}", "get"),
    ("/segments/{segment_id}", "get"),
    ("/hotels", "get"),
    ("/hotels/{hotel_id}", "get"),
    ("/transport/operators", "get"),
    ("/transport/operators/{operator_id}", "get"),
    ("/transport/fares", "get"),
    ("/planner/plan", "post"),
    ("/planner/budget", "post"),
    ("/advisories", "get"),
    ("/advisories/{advisory_id}", "get"),
    ("/emergency-contacts", "get"),
    ("/map/layers", "get"),
]


def test_key_endpoints_documented_for_agents():
    paths = app.openapi()["paths"]
    for path, method in KEY_ENDPOINTS:
        operation = paths[path][method]
        assert operation.get("summary"), f"{method} {path}: summary missing"
        assert operation.get("description"), f"{method} {path}: description missing"
        ok = operation["responses"]["200"]["content"]["application/json"]
        assert ok.get("schema"), f"{method} {path}: typed schema missing"
        assert "example" in ok, f"{method} {path}: response example missing"


def test_every_success_response_is_typed():
    for path, operations in app.openapi()["paths"].items():
        for method, operation in operations.items():
            for code, response in operation["responses"].items():
                if not code.startswith("2") or code == "204":
                    continue
                schema = (
                    response.get("content", {})
                    .get("application/json", {})
                    .get("schema")
                )
                assert schema, f"{method} {path} -> {code}: schema missing"


def test_trust_rules_stated_in_openapi_description():
    description = app.openapi()["info"]["description"]
    assert "unknown" in description
    assert "no live weather" in description
    assert "indicative" in description


def test_emergency_contacts_flat_and_grouped_shapes(client, db_session):
    """Typed union ke baad bhi dono shaklein bilkul waisi hi aati hain."""
    db_session.add(
        EmergencyContact(
            category="rescue", name="Rescue 1122 (test)", phone="1122",
            is_24h=True, sort_order=1,
        )
    )
    db_session.commit()

    flat = client.get("/emergency-contacts")
    assert flat.status_code == 200, flat.text
    assert flat.json()[0]["phone"] == "1122"
    assert flat.json()[0]["scope_label"] == "All of Hazara"

    grouped = client.get("/emergency-contacts", params={"grouped": True})
    assert grouped.status_code == 200, grouped.text
    assert grouped.json()[0]["category"] == "rescue"
    assert grouped.json()[0]["contacts"][0]["phone"] == "1122"
