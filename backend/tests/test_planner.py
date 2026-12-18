"""Module 7 (Manual Trip Planner + Budget Calculator) ke tests.

Fuel formula, budget ka hisaab barabar hona (dinon ka jama = total),
itinerary ke din, qareebi jaghon ki tartib, over-budget, economy <
standard < premium, band road aur advisory ki warning, saved trips ki
ownership, validation aur rate limit — sab yahan check hota hai.
"""

from datetime import datetime, timedelta, timezone

import planner
from auth import RateLimiter, hash_password
from main import hash_password as main_hash_password  # noqa: F401  (purana rasta)
from models import (
    Advisory,
    Destination,
    District,
    Division,
    Country,
    Hotel,
    HotelRoom,
    Province,
    Report,
    RoadSegment,
    Role,
    Route,
    TransportFare,
    User,
)

PASSWORD = "test-password-123"
NOW = datetime.now(timezone.utc)


def make_user(db_session, email, role=Role.TOURIST, name="Test User"):
    user = User(
        name=name, email=email, password_hash=hash_password(PASSWORD),
        role=role.value, is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def header_for(client, email):
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def seed_world(db_session):
    """Naran ke gird asal jaisa chhota data: route, hotels, fare, advisory."""
    country = Country(name="Pakistan", slug="pakistan", code="PK")
    db_session.add(country)
    db_session.flush()
    province = Province(country_id=country.id, name="Khyber Pakhtunkhwa", slug="kp")
    db_session.add(province)
    db_session.flush()
    division = Division(province_id=province.id, name="Hazara", slug="hazara")
    db_session.add(division)
    db_session.flush()
    mansehra = District(division_id=division.id, name="Mansehra", slug="mansehra")
    db_session.add(mansehra)
    db_session.flush()

    # conftest wala Naran hi asal destination hai; usay mukammal karte hain.
    from sqlalchemy import select

    naran = db_session.scalar(select(Destination).where(Destination.slug == "naran"))
    naran.latitude, naran.longitude = 34.9089, 73.6500
    naran.district_id = mansehra.id
    naran.category = "town"
    naran.altitude_m = 2409
    naran.best_season = "May se October"
    naran.family_suitable = True

    saif = Destination(
        name="Lake Saif-ul-Malook", slug="saif-ul-malook", description="Jheel",
        latitude=34.8769, longitude=73.6933, district_id=mansehra.id,
        parent_id=naran.id, category="lake", altitude_m=3224,
        family_suitable=True, status="published",
    )
    dudipatsar = Destination(
        name="Dudipatsar Lake", slug="dudipatsar-lake", description="Jheel",
        latitude=35.0167, longitude=74.0833, district_id=mansehra.id,
        parent_id=naran.id, category="lake", altitude_m=3800,
        family_suitable=False, status="published",
    )
    babusar = Destination(
        name="Babusar Pass", slug="babusar-pass", description="Darra",
        latitude=35.1497, longitude=74.0486, district_id=mansehra.id,
        parent_id=naran.id, category="pass", altitude_m=4173,
        family_suitable=None, status="published",
    )
    kaghan = Destination(
        name="Kaghan", slug="kaghan", description="Valley",
        latitude=34.7833, longitude=73.5333, district_id=mansehra.id,
        category="valley", altitude_m=2095, family_suitable=True,
        status="published",
    )
    draft = Destination(
        name="Draft Jagah", slug="draft-jagah", description="Chhupi hui",
        latitude=34.9, longitude=73.6, district_id=mansehra.id,
        category="valley", status="draft",
    )
    db_session.add_all([saif, dudipatsar, babusar, kaghan, draft])
    db_session.flush()

    route = Route(
        name="Mansehra to Babusar Top", slug="mansehra-babusar-top",
        start_place="Mansehra", end_place="Babusar Top",
        total_distance_km=167, is_published=True, sort_order=1,
    )
    db_session.add(route)
    db_session.flush()
    segments = [
        RoadSegment(route_id=route.id, sort_order=1, from_place="Mansehra",
                    to_place="Balakot", distance_km=35, travel_minutes=60,
                    vehicle_suitability="car"),
        RoadSegment(route_id=route.id, sort_order=2, from_place="Balakot",
                    to_place="Kaghan", to_destination_id=kaghan.id,
                    distance_km=62, travel_minutes=120,
                    vehicle_suitability="car"),
        RoadSegment(route_id=route.id, sort_order=3, from_place="Kaghan",
                    to_place="Naran", from_destination_id=kaghan.id,
                    to_destination_id=naran.id, distance_km=25,
                    travel_minutes=45, vehicle_suitability="car"),
        RoadSegment(route_id=route.id, sort_order=4, from_place="Naran",
                    to_place="Babusar Top", from_destination_id=naran.id,
                    to_destination_id=babusar.id, distance_km=45,
                    travel_minutes=90, vehicle_suitability="jeep",
                    seasonal_note="Baraf mein band ho jata hai."),
    ]
    db_session.add_all(segments)
    db_session.flush()

    # Kaghan -> Naran par taaza verified "closed" report.
    db_session.add(Report(
        segment_id=segments[2].id, status="closed", condition="damaged",
        closure_reason="landslide", note="Pahari giri hai",
        reporter_name="Local Reporter", source="verified_reporter",
        verification_status="approved", moderated_at=NOW,
        expires_at=NOW + timedelta(hours=48),
    ))

    for index, price in enumerate([4000, 6000, 9000, 15000]):
        hotel = Hotel(
            destination_id=naran.id, name=f"Hotel {index + 1}",
            price_min=price, price_max=price + 2000, status="published",
        )
        db_session.add(hotel)
        db_session.flush()
        db_session.add(HotelRoom(
            hotel_id=hotel.id, name="Standard Room", price_normal=price,
            status="published",
        ))

    db_session.add(TransportFare(
        operator_id=None, from_place="Naran", to_place="Lake Saif-ul-Malook",
        from_destination_id=naran.id, to_destination_id=saif.id,
        fare_min=6000, fare_max=10000, fare_type="per_vehicle",
        vehicle_type="jeep", status="published",
    ))

    db_session.add(Advisory(
        title="Naran mein barish ki peshgoi",
        body="Agale do din tez barish ho sakti hai, nadi naalon se door rahein.",
        advisory_type="weather", severity="warning",
        destination_id=naran.id, source="District administration",
        starts_at=NOW - timedelta(hours=1), ends_at=NOW + timedelta(days=2),
        status="published", published_at=NOW,
    ))
    db_session.commit()
    return {"naran": naran, "saif": saif, "kaghan": kaghan}


PLAN = {
    "start_place": "Mansehra",
    "destination_slug": "naran",
    "days": 3,
    "adults": 2,
    "children": 2,
    "budget_pkr": 100000,
    "vehicle": "own_car",
    "travel_type": "family",
    "accommodation_level": "standard",
}


# ---------- Pure hisaab ----------

def test_fuel_formula_exact():
    # Roadmap formula: (distance / average) x price
    assert planner.fuel_cost(240, 12, 280) == 5600
    assert planner.fuel_cost(244, 12, 280) == round(244 / 12 * 280)
    assert planner.fuel_cost(0, 12, 280) == 0
    assert planner.fuel_cost(100, 0, 280) == 0


def test_pick_price_levels_and_entry_fee():
    prices = [15000, 4000, 9000, 6000]
    assert planner.pick_price(prices, "economy") == 4000
    assert planner.pick_price(prices, "standard") == 9000
    assert planner.pick_price(prices, "premium") == 9000
    assert planner.pick_price([], "standard") is None
    assert planner.parse_entry_fee("Rs 200") == 200
    assert planner.parse_entry_fee("1,000") == 1000
    assert planner.parse_entry_fee("Season par hai") is None
    assert planner.parse_entry_fee(None) is None


def test_order_attractions_family_and_no_duplicates():
    pool = [
        {"name": "A", "category": "lake", "distance_km": 5, "altitude_m": 3200,
         "family_suitable": True, "is_attraction": True},
        {"name": "B", "category": "lake", "distance_km": 9, "altitude_m": 3800,
         "family_suitable": False, "is_attraction": True},
        {"name": "C", "category": "valley", "distance_km": 12, "altitude_m": 2200,
         "family_suitable": True, "is_attraction": False},
        {"name": "D", "category": "pass", "distance_km": 45, "altitude_m": 4173,
         "family_suitable": None, "is_attraction": True},
    ]
    family = planner.order_attractions(pool, "family", children=2)
    names = [p["name"] for p in family]
    assert "B" not in names  # bachon ke saath na-munasib jagah bahar
    assert len(names) == len(set(names))
    adventure = planner.order_attractions(pool, "adventure", children=0)
    assert adventure[0]["name"] == "D"  # sab se unchi jagah pehle


# ---------- Plan API ----------

def test_plan_naran_family_reconciles(client, db_session):
    seed_world(db_session)
    response = client.post("/planner/plan", json=PLAN)
    assert response.status_code == 200, response.text
    plan = response.json()

    assert len(plan["itinerary"]) == 3
    budget = plan["budget"]
    assert sum(line["amount"] for line in budget["lines"]) == budget["total"]
    assert sum(day["estimated_cost"] for day in plan["itinerary"]) == budget["total"]
    assert budget["per_person"] == round(budget["total"] / 4)

    # Fasla route segments se: 35 + 62 + 25 = 122 km one way.
    assert plan["route"]["distance_one_way_km"] == 122
    assert plan["route"]["round_trip_km"] == 244
    assert len(plan["route"]["segments"]) == 3

    # Fuel line roadmap formula par hai.
    fuel = next(line for line in budget["lines"] if line["key"] == "fuel" or line["key"] == "travel")
    assert fuel["amount"] == planner.fuel_cost(244, 12, planner.FUEL_PRICE_PKR)

    # Dusra din Saif-ul-Malook (family), Dudipatsar nahi; fare guide se 8000.
    day2_places = [p["slug"] for p in plan["itinerary"][1]["places"]]
    assert day2_places == ["saif-ul-malook"]
    local = next(line for line in budget["lines"] if line["key"] == "local_transport")
    assert local["amount"] == 8000
    assert local["basis"] == "fare_guide"

    # Stay asal hotel qeematon se, basis saaf likha hai.
    stay = next(line for line in budget["lines"] if line["key"] == "stay")
    assert stay["basis"] == "indicative_hotel_price"

    # Band road aur advisory dono warning mein hain.
    warning_text = " ".join(w["title"] + w["detail"] for w in plan["warnings"])
    assert "closed" in warning_text
    assert "barish" in warning_text
    assert len(plan["advisories"]) == 1

    comparison = plan["comparison"]
    assert comparison["economy"]["total"] < comparison["standard"]["total"]
    assert comparison["standard"]["total"] < comparison["premium"]["total"]
    assert plan["over_budget"] is False


def test_budget_endpoint_matches_plan(client, db_session):
    seed_world(db_session)
    plan = client.post("/planner/plan", json=PLAN).json()
    budget = client.post("/planner/budget", json=PLAN)
    assert budget.status_code == 200, budget.text
    assert budget.json()["budget"]["total"] == plan["budget"]["total"]


def test_over_budget_suggestions(client, db_session):
    seed_world(db_session)
    response = client.post("/planner/plan", json={**PLAN, "budget_pkr": 20000})
    plan = response.json()
    assert plan["over_budget"] is True
    assert plan["suggestions"]
    assert any("Economy" in s for s in plan["suggestions"])


def test_day_counts_and_reconciliation(client, db_session):
    seed_world(db_session)
    for days in (1, 2, 5, 15):
        response = client.post("/planner/plan", json={**PLAN, "days": days})
        assert response.status_code == 200, response.text
        plan = response.json()
        assert len(plan["itinerary"]) == days
        assert (
            sum(day["estimated_cost"] for day in plan["itinerary"])
            == plan["budget"]["total"]
        )
        slugs = [
            place["slug"]
            for day in plan["itinerary"]
            for place in day["places"]
            if place["slug"] not in ("naran",)
        ]
        assert len(slugs) == len(set(slugs))  # koi jagah dobara nahi


def test_unknown_origin_distance_honest(client, db_session):
    seed_world(db_session)
    response = client.post(
        "/planner/plan", json={**PLAN, "start_place": "Chhota Gaon XYZ"}
    )
    plan = response.json()
    assert plan["route"]["distance_one_way_km"] is None
    travel = next(
        line for line in plan["budget"]["lines"] if line["key"] == "travel"
    )
    assert travel["amount"] == 0
    assert travel["basis"] == "not_included"


def test_known_city_origin_estimate(client, db_session):
    seed_world(db_session)
    response = client.post(
        "/planner/plan", json={**PLAN, "start_place": "Islamabad"}
    )
    plan = response.json()
    assert plan["route"]["distance_one_way_km"] > 100
    assert "estimated" in plan["route"]["distance_basis"]


def test_rented_jeep_and_public_transport(client, db_session):
    seed_world(db_session)
    rented = client.post(
        "/planner/plan", json={**PLAN, "vehicle": "rented_jeep"}
    ).json()
    travel = next(
        line for line in rented["budget"]["lines"] if line["key"] == "travel"
    )
    assert travel["amount"] == planner.RENTED_JEEP_PER_DAY * 3
    local = next(
        line for line in rented["budget"]["lines"]
        if line["key"] == "local_transport"
    )
    assert local["amount"] == 0 and local["basis"] == "included"

    public = client.post(
        "/planner/plan", json={**PLAN, "vehicle": "public"}
    ).json()
    travel = next(
        line for line in public["budget"]["lines"] if line["key"] == "travel"
    )
    assert travel["amount"] > 0 and travel["basis"] == "estimate"


def test_hotel_fallback_is_labelled_estimate(client, db_session):
    seed_world(db_session)
    # Kaghan ke apne hotels nahi hain — stay andaza hoga, saaf likha hua.
    response = client.post(
        "/planner/plan", json={**PLAN, "destination_slug": "kaghan"}
    )
    plan = response.json()
    stay = next(line for line in plan["budget"]["lines"] if line["key"] == "stay")
    assert stay["basis"] == "estimate"
    assert stay["amount"] == planner.STAY_FALLBACK_PER_NIGHT["standard"] * 1 * 2


def test_entry_fee_parsed_and_unparsed(client, db_session):
    world = seed_world(db_session)
    world["naran"].entry_fee = "Rs 200"
    db_session.commit()
    plan = client.post("/planner/plan", json=PLAN).json()
    entry = next(
        line for line in plan["budget"]["lines"] if line["key"] == "entry_fees"
    )
    assert entry["amount"] == 200 * 4

    world["naran"].entry_fee = "Season par hai"
    db_session.commit()
    plan = client.post("/planner/plan", json=PLAN).json()
    assert not any(
        line["key"] == "entry_fees" for line in plan["budget"]["lines"]
    )
    assert any("Entry fee" in w["title"] for w in plan["warnings"])


def test_validation(client, db_session):
    seed_world(db_session)
    assert client.post("/planner/plan", json={**PLAN, "days": 0}).status_code == 422
    assert client.post("/planner/plan", json={**PLAN, "days": 16}).status_code == 422
    assert client.post("/planner/plan", json={**PLAN, "adults": 0}).status_code == 422
    assert client.post("/planner/plan", json={**PLAN, "children": 16}).status_code == 422
    assert client.post(
        "/planner/plan", json={**PLAN, "adults": 20, "children": 15}
    ).status_code == 422
    assert client.post(
        "/planner/plan", json={**PLAN, "vehicle": "helicopter"}
    ).status_code == 422
    assert client.post(
        "/planner/plan", json={**PLAN, "total": 1}
    ).status_code == 422
    assert client.post(
        "/planner/plan", json={**PLAN, "destination_slug": "nahi-hai"}
    ).status_code == 404
    assert client.post(
        "/planner/plan", json={**PLAN, "destination_slug": "draft-jagah"}
    ).status_code == 404


def test_rate_limit(client, db_session, monkeypatch):
    seed_world(db_session)
    monkeypatch.setattr(planner, "plan_limiter", RateLimiter(2, 600))
    assert client.post("/planner/plan", json=PLAN).status_code == 200
    assert client.post("/planner/plan", json=PLAN).status_code == 200
    assert client.post("/planner/plan", json=PLAN).status_code == 429


# ---------- Saved trips ----------

def test_saved_trips_ownership_and_share(client, db_session):
    seed_world(db_session)
    make_user(db_session, "ali@test.com", name="Ali")
    make_user(db_session, "sara@test.com", name="Sara")
    ali = header_for(client, "ali@test.com")
    sara = header_for(client, "sara@test.com")

    # Guest save nahi kar sakta.
    assert client.post(
        "/auth/me/trips", json={"inputs": PLAN}
    ).status_code == 401

    saved = client.post(
        "/auth/me/trips", json={"inputs": PLAN, "share": True}, headers=ali
    )
    assert saved.status_code == 201, saved.text
    trip = saved.json()
    assert trip["total_estimated"] == trip["result"]["budget"]["total"]
    assert trip["share_token"]

    mine = client.get("/auth/me/trips", headers=ali).json()
    assert len(mine) == 1 and mine[0]["id"] == trip["id"]
    assert client.get("/auth/me/trips", headers=sara).json() == []

    # Dusra user trip dekh ya delete nahi kar sakta — 404, hai bhi nahi pata.
    assert client.get(f"/auth/me/trips/{trip['id']}", headers=sara).status_code == 404
    assert client.delete(
        f"/auth/me/trips/{trip['id']}", headers=sara
    ).status_code == 404

    # Share link baghair login ke khulta hai, sirf parhne ke liye.
    shared = client.get(f"/planner/shared/{trip['share_token']}")
    assert shared.status_code == 200
    assert shared.json()["result"]["budget"]["total"] == trip["total_estimated"]

    # Share band karne par link mar jata hai.
    assert client.delete(
        f"/auth/me/trips/{trip['id']}/share", headers=ali
    ).status_code == 204
    assert client.get(f"/planner/shared/{trip['share_token']}").status_code == 404

    # Dobara share, phir delete.
    reshared = client.post(f"/auth/me/trips/{trip['id']}/share", headers=ali)
    assert reshared.status_code == 200 and reshared.json()["share_token"]
    assert client.delete(
        f"/auth/me/trips/{trip['id']}", headers=ali
    ).status_code == 204
    assert client.get("/auth/me/trips", headers=ali).json() == []


def test_admin_stats_counts_saved_trips(client, db_session):
    seed_world(db_session)
    make_user(db_session, "admin@test.com", role=Role.SUPER_ADMIN)
    make_user(db_session, "ali@test.com")
    ali = header_for(client, "ali@test.com")
    admin = header_for(client, "admin@test.com")
    client.post("/auth/me/trips", json={"inputs": PLAN}, headers=ali)
    stats = client.get("/admin/stats", headers=admin)
    assert stats.status_code == 200, stats.text
    assert stats.json()["saved_trips"] == 1
