from datetime import datetime, timedelta, timezone

from models import Report

GOOD = {"status": "closed", "reporter_name": "Shahid", "note": "Landslide on the road"}


def test_create_report_returns_201(client):
    response = client.post("/destinations/naran/reports", json=GOOD)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "closed"
    assert body["reporter_name"] == "Shahid"
    assert body["id"] > 0


def test_invalid_status_is_rejected(client):
    response = client.post("/destinations/naran/reports", json={**GOOD, "status": "flooded"})
    assert response.status_code == 422


def test_too_short_name_is_rejected(client):
    response = client.post("/destinations/naran/reports", json={**GOOD, "reporter_name": "A"})
    assert response.status_code == 422


def test_too_long_note_is_rejected(client):
    response = client.post("/destinations/naran/reports", json={**GOOD, "note": "x" * 301})
    assert response.status_code == 422


def test_unknown_destination_returns_404(client):
    assert client.get("/destinations/nowhere/reports").status_code == 404
    assert client.post("/destinations/nowhere/reports", json=GOOD).status_code == 404


def test_status_is_unknown_without_reports(client):
    body = client.get("/destinations/naran/reports").json()
    assert body["current_status"] == "unknown"
    assert body["reports"] == []


def test_newest_report_decides_current_status(client, db_session):
    # Nayi reports pending aati hain; moderator approve kare tab hi
    # public status banta hai. Yahan approval database se diya hai.
    client.post("/destinations/naran/reports", json={**GOOD, "status": "closed"})
    client.post(
        "/destinations/naran/reports",
        json={**GOOD, "status": "open", "reporter_name": "Ali"},
    )
    body = client.get("/destinations/naran/reports").json()
    assert body["current_status"] == "unknown"  # abhi verification baaki hai
    assert body["reports"] == []
    for report in db_session.query(Report).all():
        report.verification_status = "approved"
    db_session.commit()
    body = client.get("/destinations/naran/reports").json()
    assert body["current_status"] == "open"
    assert len(body["reports"]) == 2
    assert body["reports"][0]["status"] == "open"  # nayi report sab se upar


def test_old_report_does_not_count_as_current(client, db_session):
    old = datetime.now(timezone.utc) - timedelta(hours=72)
    db_session.add(
        Report(destination_id=1, status="closed", reporter_name="Ali", note=None, created_at=old)
    )
    db_session.commit()
    body = client.get("/destinations/naran/reports").json()
    assert body["current_status"] == "unknown"  # 72 ghante purani report par bharosa nahi
    assert len(body["reports"]) == 1  # lekin list mein dikhti hai
