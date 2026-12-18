"""Manual Trip Planner aur Budget Calculator (Module 7).

Sir ke roadmap ka flagship feature: tourist starting location, destination,
din, log, budget, gaari, travel type aur stay level deta hai, aur platform
day-by-day itinerary aur estimated kharcha bana kar deta hai.

Ahem usool — ye AI nahi hai:
- Plan deterministic rules se banta hai: route segments ka asal data,
  qareebi jaghein, fare guide, hotel rooms ki indicative qeematein aur
  saaf hisaab ke formula. Wohi inputs hamesha wohi plan dete hain.
- Har number ke saath us ki bunyaad (basis) likhi hoti hai: fare guide,
  indicative hotel price, ya estimate. Jo cheez maloom nahi (masalan entry
  fee), woh hisaab mein chupke se nahi ghusti — note ban kar saamne aati hai.
- Road status sirf verified reports se aata hai (Module 3 wala usool);
  taaza khabar na ho to plan saaf kehta hai ke status maloom nahi.
- Fuel ka formula roadmap wala hai: (total distance / average) x price.

Constants (fuel price, khana, fallback stay) settings hain: environment se
badal sakte hain, default takreeban bazaar ke hisaab se hain aur jawab mein
"estimate" likha hota hai. Asal qeemat season aur jagah par hai.
"""

import math
import os
import re
import secrets
from collections import deque
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from assistance import is_active
from auth import RateLimiter, client_ip, get_current_user, get_db
from models import (
    Advisory,
    Destination,
    Hotel,
    RoadSegment,
    Route,
    TransportFare,
    Trip,
    User,
)
from places import distance_km as haversine_km
from roads import segment_statuses

# ---------- Settings: takreeban qeematein, env se badal sakti hain ----------
# Ye pakki qeematein nahi hain. Jawab mein har aisi line par "estimate"
# likha jata hai taake tourist ko pata ho ke ye andaza hai, bill nahi.

def _env_number(name: str, default: float) -> float:
    """Env setting parhta hai; ghalat ya manfi value par saaf error.

    Bina check ke PLANNER_FUEL_PRICE_PKR=-5 jaisi setting poora budget
    manfi kar deti thi aur ghalat text server ko ajeeb error se girata
    tha. Ab wajah saaf likhi aati hai.
    """
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError:
        raise RuntimeError(f"{name} must be a number, not '{raw}'.") from None
    if value <= 0:
        raise RuntimeError(f"{name} must be greater than zero.")
    return value


FUEL_PRICE_PKR = int(_env_number("PLANNER_FUEL_PRICE_PKR", 280))  # per litre
# Pahari raste par aam average (km per litre).
FUEL_AVERAGE_KM = {
    "own_car": _env_number("PLANNER_CAR_AVERAGE_KM", 12),
    "own_jeep": _env_number("PLANNER_JEEP_AVERAGE_KM", 8),
}
# Khana per shakhs per din, stay level ke hisaab se. Bachay aadha.
FOOD_PER_PERSON_DAY = {"economy": 1200, "standard": 1800, "premium": 3000}
# Hotel data na mile to ek kamray ki raat ka andaza, level ke hisaab se.
STAY_FALLBACK_PER_NIGHT = {"economy": 4000, "standard": 7000, "premium": 14000}
# Rented jeep poore din ke liye (driver samet) takreeban.
RENTED_JEEP_PER_DAY = int(_env_number("PLANNER_RENTED_JEEP_PER_DAY", 12000))
# Public transport ka andaza: per shakhs per km.
PUBLIC_FARE_PER_KM = _env_number("PLANNER_PUBLIC_FARE_PER_KM", 8)
# Qareebi jagah tak local jeep, jab fare guide mein woh rasta na ho.
LOCAL_JEEP_ESTIMATE = int(_env_number("PLANNER_LOCAL_JEEP_ESTIMATE", 4000))
# Toll aur chhota mota kharcha (apni/rented gaari par), faslay ke hisaab se.
TOLLS_SHORT_TRIP = 500
TOLLS_LONG_TRIP = 1000
TOLLS_LONG_KM = 80
# Emergency buffer: kul kharchay ka itna hissa alag rakha jata hai.
EMERGENCY_BUFFER_PERCENT = 5
# Seedha (haversine) fasla road par lamba hota hai; paharon mein aur bhi.
ROAD_FACTOR = 1.4

# Mashhoor shehron ke takreeban coordinates, sirf faslay ke andaze ke liye
# jab start place route segments par na ho. Ye jaghein platform ki
# destinations nahi hain, sirf planner ki sahulat hai.
KNOWN_ORIGINS = {
    "islamabad": (33.7294, 73.0931),
    "rawalpindi": (33.5651, 73.0169),
    "lahore": (31.5497, 74.3436),
    "peshawar": (34.0151, 71.5249),
    "abbottabad": (34.1463, 73.2117),
    "mansehra": (34.3302, 73.1968),
    "balakot": (34.5489, 73.3536),
    "muzaffarabad": (34.37, 73.4711),
    "haripur": (33.9946, 72.9331),
    "karachi": (24.8608, 67.0011),
}

Vehicle = Literal["own_car", "own_jeep", "rented_jeep", "public"]
TravelType = Literal["family", "couple", "friends", "solo", "adventure", "relaxed"]
StayLevel = Literal["economy", "standard", "premium"]

# Plan banana mehenga kaam nahi, lekin spam rokne ke liye hadh phir bhi hai.
plan_limiter = RateLimiter(max_attempts=60, window_seconds=10 * 60)
save_limiter = RateLimiter(max_attempts=30, window_seconds=60 * 60)
# Share token lamba random hai, andaza mumkin nahi; phir bhi koi
# script hazaron koshishen na kare, is liye hadh hai.
shared_limiter = RateLimiter(max_attempts=120, window_seconds=10 * 60)


# ---------- Inputs ----------

class PlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    start_place: str = Field(min_length=2, max_length=80)
    # Start place platform ki destination ho to us ka slug (fasla pakka
    # route se nikalta hai); warna sirf naam kaafi hai.
    origin_slug: str | None = Field(default=None, max_length=100)
    destination_slug: str = Field(min_length=2, max_length=100)
    days: int = Field(ge=1, le=15)
    adults: int = Field(ge=1, le=20)
    children: int = Field(default=0, ge=0, le=15)
    budget_pkr: int | None = Field(default=None, ge=0, le=10_000_000)
    vehicle: Vehicle = "own_car"
    travel_type: TravelType = "family"
    accommodation_level: StayLevel = "standard"

    @model_validator(mode="after")
    def _people_limit(self):
        if self.adults + self.children > 30:
            raise ValueError("The total number of people cannot exceed 30")
        return self


class SaveTripIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=160)
    inputs: PlanIn
    share: bool = False


# ---------- Saaf hisaab: chhote pure functions ----------
# Ye functions database ko haath nahi lagate; wohi inputs, wohi jawab.
# Isi liye in ke unit tests seedhe aur pakke hain.

def fuel_cost(distance_km: float, average_km_per_litre: float, price_per_litre: int) -> int:
    """Roadmap ka formula: (total distance / fuel average) x fuel price."""
    if distance_km <= 0 or average_km_per_litre <= 0:
        return 0
    return round((distance_km / average_km_per_litre) * price_per_litre)


def rooms_needed(adults: int) -> int:
    """Ek kamra do baron ke liye; bachay walidain ke saath rehte hain."""
    return max(1, math.ceil(adults / 2))


def _round_hundred(amount: float) -> int:
    """Andazay wali qeemat ko qareebi sau par rakhta hai — jhooti durusti nahi."""
    return int(round(amount / 100.0)) * 100


def pick_price(prices: list[int], level: str) -> int | None:
    """Hotel qeematon mein se level ke hisaab se qeemat chunta hai.

    Economy sasti taraf se, premium mehngi taraf se, standard darmiyan se.
    Ek hi qeemat ho to teeno level wahi lete hain — data jitna hai utna hi.
    """
    if not prices:
        return None
    ordered = sorted(prices)
    if level == "economy":
        index = max(0, math.ceil(len(ordered) * 0.25) - 1)
    elif level == "premium":
        index = min(len(ordered) - 1, math.ceil(len(ordered) * 0.75) - 1)
    else:
        index = len(ordered) // 2
    return ordered[index]


_ENTRY_FEE_PATTERN = re.compile(r"^\s*(?:rs\.?|pkr)?\s*([\d,]+)\s*$", re.IGNORECASE)


def parse_entry_fee(text: str | None) -> int | None:
    """Entry fee sirf tab number banti hai jab woh saaf ek raqam ho.

    "Rs 200" chalega; "season par hai" jaisi baat number nahi banti —
    woh note ban kar plan mein aati hai, hisaab mein nahi ghusti.
    """
    if not text:
        return None
    match = _ENTRY_FEE_PATTERN.match(text)
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def order_attractions(pool: list[dict], travel_type: str, children: int) -> list[dict]:
    """Qareebi jaghon ko dinon mein baantne ki tartib.

    Usool:
    - Family/couple safar mein woh jagah pehle nahi aati jo family ke liye
      munasib nahi likhi (masalan Ansoo Lake ki sakht chadhai); bachay
      saath hon to aisi jagah plan se bahar rehti hai.
    - Adventure mein unchi aur mushkil jaghein pehle.
    - Relaxed mein qareeb aur asaan jaghein pehle.
    - Categories ghumti rehti hain taake har din ek jaisa na lage
      (jheel ke baad jheel nahi, darmiyan mein valley ya town).
    """
    items = list(pool)
    if children > 0 or travel_type in ("family", "couple"):
        items = [p for p in items if p.get("family_suitable") is not False]
    if travel_type == "adventure":
        items.sort(key=lambda p: (-(p.get("altitude_m") or 0), p["distance_km"]))
    elif travel_type == "relaxed":
        items.sort(key=lambda p: (p["distance_km"], -(p.get("altitude_m") or 0)))
    else:
        # Aam tartib: jo jagah destination ki apni attraction hai woh pehle,
        # phir fasla.
        items.sort(key=lambda p: (0 if p.get("is_attraction") else 1, p["distance_km"]))

    # Category rotation: ek category ki jaghein lagataar na aayein.
    ordered: list[dict] = []
    remaining = items[:]
    last_category = None
    while remaining:
        pick = next(
            (p for p in remaining if p.get("category") != last_category),
            remaining[0],
        )
        ordered.append(pick)
        remaining.remove(pick)
        last_category = pick.get("category")
    return ordered


def _line(key: str, label: str, amount: int, basis: str, detail: str) -> dict:
    return {
        "key": key,
        "label": label,
        "amount": int(amount),
        "basis": basis,
        "detail": detail,
    }


def calculate_budget(inputs: dict, facts: dict, level: str) -> dict:
    """Ek stay level ka poora budget. Har line ke saath bunyaad likhi hai.

    facts woh asal data hai jo database se aaya (fasla, hotel qeematein,
    fare guide). Jo cheez facts mein nahi, woh yahan ijaad nahi hoti —
    line zero rehti hai aur bunyaad mein wajah likhi hoti hai.
    """
    days = inputs["days"]
    adults = inputs["adults"]
    children = inputs["children"]
    people = adults + children
    vehicle = inputs["vehicle"]
    nights = max(0, days - 1)
    rooms = rooms_needed(adults)
    distance = facts.get("distance_one_way_km")
    round_trip_km = distance * 2 if distance else None

    lines: list[dict] = []

    # --- Safar: fuel / rented jeep / public transport ---
    if vehicle in FUEL_AVERAGE_KM:
        average = FUEL_AVERAGE_KM[vehicle]
        if round_trip_km:
            amount = fuel_cost(round_trip_km, average, FUEL_PRICE_PKR)
            lines.append(_line(
                "travel", "Fuel", amount, "estimate",
                f"{round_trip_km:.0f} km round trip / {average:g} km per litre "
                f"x Rs {FUEL_PRICE_PKR} per litre. {facts['distance_basis']}",
            ))
        else:
            lines.append(_line(
                "travel", "Fuel", 0, "not_included",
                "The distance from the start place is not known, so fuel is "
                "not included in the estimate. Try planning from a "
                "well-known nearby city.",
            ))
    elif vehicle == "rented_jeep":
        amount = RENTED_JEEP_PER_DAY * days
        lines.append(_line(
            "travel", "Rented jeep (with driver)", amount, "estimate",
            f"Rs {RENTED_JEEP_PER_DAY:,} per day x {days} days, approximately. "
            "Agree the exact fare with the driver; local sightseeing is "
            "assumed to be included.",
        ))
    else:  # public transport
        if round_trip_km:
            amount = _round_hundred(round_trip_km * PUBLIC_FARE_PER_KM * people)
            lines.append(_line(
                "travel", "Public transport", amount, "estimate",
                f"{round_trip_km:.0f} km round trip, {people} people, approximately "
                f"Rs {PUBLIC_FARE_PER_KM:g} per person per km. {facts['distance_basis']}",
            ))
        else:
            lines.append(_line(
                "travel", "Public transport", 0, "not_included",
                "The distance from the start place is not known, so the fare "
                "is not included in the estimate.",
            ))

    # --- Stay: asal hotel qeematein, warna saaf likha andaza ---
    if nights == 0:
        lines.append(_line(
            "stay", "Stay", 0, "not_included",
            "This is a day trip, so no overnight stay is included.",
        ))
    else:
        price = pick_price(facts.get("hotel_prices") or [], level)
        if price is not None:
            place = facts.get("hotel_price_place") or facts["destination"]["name"]
            lines.append(_line(
                "stay", "Stay", price * rooms * nights, "indicative_hotel_price",
                f"Based on indicative hotel prices in {place}, {level} level: "
                f"Rs {price:,} per room x {rooms} room(s) x {nights} night(s). "
                "The hotel will confirm the exact price.",
            ))
        else:
            price = STAY_FALLBACK_PER_NIGHT[level]
            lines.append(_line(
                "stay", "Stay", price * rooms * nights, "estimate",
                f"No hotel price was found in the data for "
                f"{facts['destination']['name']}, so this is a {level}-level "
                f"estimate: Rs {price:,} per room x {rooms} room(s) x "
                f"{nights} night(s).",
            ))

    # --- Khana ---
    food_rate = FOOD_PER_PERSON_DAY[level]
    food_people = adults + children / 2
    lines.append(_line(
        "food", "Food and drink", _round_hundred(food_rate * food_people * days),
        "estimate",
        f"Rs {food_rate:,} per person per day ({level} level), children "
        f"at half rate, {days} days.",
    ))

    # --- Local transport: fare guide pehle, warna likha hua andaza ---
    local_total = 0
    local_details: list[str] = []
    if vehicle == "rented_jeep":
        lines.append(_line(
            "local_transport", "Local jeep / sightseeing", 0, "included",
            "Local sightseeing is assumed to be included with the rented jeep, so no separate cost has been added.",
        ))
    else:
        for attraction in facts.get("scheduled_attractions", []):
            fare = attraction.get("fare_amount")
            if fare:
                local_total += fare
                local_details.append(
                    f"{attraction['name']}: Rs {fare:,} ({attraction['fare_basis']})"
                )
        access = facts.get("access_fare")
        if access:
            local_total += access["amount"]
            local_details.append(
                f"{access['label']}: Rs {access['amount']:,} ({access['basis']})"
            )
        if local_total:
            # Bunyad wahi likhte hain jo asal hai: saari lines fare
            # guide se hon tab hi "fare_guide", warna "estimate".
            basis = (
                "fare_guide"
                if all("fare guide" in detail for detail in local_details)
                else "estimate"
            )
            lines.append(_line(
                "local_transport", "Local jeep / sightseeing", local_total,
                basis, "; ".join(local_details) + ". Fares are indicative.",
            ))
        else:
            lines.append(_line(
                "local_transport", "Local jeep / sightseeing", 0, "not_included",
                "This plan has no separate local-jeep destination, so this "
                "cost is not included.",
            ))

    # --- Entry fees: sirf jab saaf raqam maloom ho ---
    entry_fee = parse_entry_fee(facts["destination"].get("entry_fee"))
    if entry_fee:
        lines.append(_line(
            "entry_fees", "Entry fees", entry_fee * people, "destination_data",
            f"Rs {entry_fee:,} per person x {people} people "
            f"(from the information for {facts['destination']['name']}).",
        ))

    # --- Tolls ---
    if vehicle in ("own_car", "own_jeep", "rented_jeep") and distance:
        tolls = TOLLS_LONG_TRIP if distance > TOLLS_LONG_KM else TOLLS_SHORT_TRIP
        lines.append(_line(
            "tolls", "Tolls and small expenses", tolls, "estimate",
            "An estimate for road tolls and small incidental expenses.",
        ))

    # --- Emergency buffer ---
    subtotal = sum(line["amount"] for line in lines)
    buffer = _round_hundred(subtotal * EMERGENCY_BUFFER_PERCENT / 100)
    if buffer:
        lines.append(_line(
            "emergency_buffer", "Emergency buffer", buffer, "estimate",
            f"{EMERGENCY_BUFFER_PERCENT}% of the total cost has been set aside — "
            "for changes to the vehicle, the weather or the plan.",
        ))

    total = sum(line["amount"] for line in lines)
    return {
        "level": level,
        "lines": lines,
        "total": total,
        "per_person": round(total / people) if people else total,
        "rooms": rooms,
        "nights": nights,
    }


def _place_notes(place: dict, inputs: dict) -> list[str]:
    """Jagah ki asal maloomat se ehtiyaat wali baatein — ijaad kuch nahi."""
    notes: list[str] = []
    altitude = place.get("altitude_m")
    if altitude and altitude >= 3000:
        notes.append(
            f"The altitude is {altitude:,} m — watch out for breathlessness "
            "and headaches, and take it easy on the first day."
        )
    if place.get("family_suitable") is False:
        notes.append(
            "This place is not listed as suitable for families/children — "
            "only experienced travellers should go."
        )
    if place.get("restrictions"):
        notes.append(place["restrictions"])
    if place.get("mobile_coverage"):
        notes.append(place["mobile_coverage"])
    return notes


def build_itinerary(inputs: dict, facts: dict, budget: dict) -> list[dict]:
    """Day-by-day plan. Dinon ka kharcha budget ki lines se hi bantta hai,
    is liye dinon ka jama hamesha kul total ke barabar hota hai."""
    days = inputs["days"]
    destination = facts["destination"]
    start = inputs["start_place"]
    scheduled = facts.get("scheduled_attractions", [])
    lines = {line["key"]: line["amount"] for line in budget["lines"]}

    # Kharchay ki taqseem: fuel aadha jane par, aadha wapsi par; stay har
    # raat; khana har din; local jeep usi din jis din woh jagah hai.
    travel_total = lines.get("travel", 0)
    stay_total = lines.get("stay", 0)
    food_total = lines.get("food", 0)
    nights = max(0, days - 1)
    stay_per_night = stay_total // nights if nights else 0
    food_per_day = food_total // days if days else 0

    attraction_by_day: dict[int, dict] = {}
    middle_days = list(range(2, days)) if days > 2 else []
    for day_number, attraction in zip(middle_days, scheduled, strict=False):
        attraction_by_day[day_number] = attraction
    # Do din ka safar ho to pehli sair dusre din subah ho jati hai.
    if days == 2 and scheduled:
        attraction_by_day[2] = scheduled[0]
    if days == 1 and scheduled:
        attraction_by_day[1] = scheduled[0]

    itinerary: list[dict] = []
    for day in range(1, days + 1):
        places: list[dict] = []
        notes: list[str] = []
        cost = food_per_day
        if day < days:
            cost += stay_per_night
        if day == 1:
            cost += travel_total // 2 if days > 1 else travel_total
            cost += lines.get("tolls", 0) + lines.get("entry_fees", 0)
            access = facts.get("access_fare")
            if access and inputs["vehicle"] != "rented_jeep":
                cost += access["amount"]
        if day == days and days > 1:
            cost += travel_total - travel_total // 2
            cost += lines.get("emergency_buffer", 0)
        if days == 1:
            cost += lines.get("emergency_buffer", 0)

        attraction = attraction_by_day.get(day)
        if attraction and inputs["vehicle"] != "rented_jeep":
            cost += attraction.get("fare_amount") or 0

        if day == 1 and days > 1:
            title = f"{start} to {destination['name']}"
            detail = _travel_detail(inputs, facts, arriving=True)
            places.append(_place_ref(destination))
            notes.extend(_place_notes(destination, inputs))
            if destination.get("best_season"):
                notes.append(f"Best season: {destination['best_season']}.")
        elif day == days and days > 1:
            if attraction:
                title = f"{attraction['name']}, then the return journey"
                detail = (
                    f"Morning visit to {attraction['name']}, breakfast, then the "
                    f"journey back to {start}."
                )
                places.append(_place_ref(attraction))
                notes.extend(_place_notes(attraction, inputs))
            else:
                title = f"Return from {destination['name']}"
                detail = (
                    "A morning stroll and breakfast, then the journey back. "
                    "Check the road status again before you set off."
                )
                places.append(_place_ref(destination))
        elif day == 1 and days == 1:
            title = f"{start} to {destination['name']} — day trip"
            detail = _travel_detail(inputs, facts, arriving=True)
            detail += " The return journey is also on the same day, by evening."
            places.append(_place_ref(destination))
            if attraction:
                places.append(_place_ref(attraction))
                notes.extend(_place_notes(attraction, inputs))
            notes.extend(_place_notes(destination, inputs))
        else:
            if attraction:
                title = attraction["name"]
                detail = (
                    f"The whole day is set aside for {attraction['name']}. "
                    "Check the road status in the morning before setting "
                    f"off, and be back in {destination['name']} by evening."
                )
                places.append(_place_ref(attraction))
                notes.extend(_place_notes(attraction, inputs))
            else:
                title = f"A rest day in {destination['name']}"
                detail = (
                    "Sightseeing nearby, local food and rest. This day is also a "
                    "buffer — if the weather or the road forces a change of "
                    "plan, there is room for it here."
                )
                places.append(_place_ref(destination))

        itinerary.append({
            "day": day,
            "title": title,
            "detail": detail,
            "places": places,
            "notes": notes,
            "estimated_cost": int(cost),
        })

    # Rounding ka farq aakhri din mein mila kar hisaab barabar rakha jata hai.
    difference = budget["total"] - sum(d["estimated_cost"] for d in itinerary)
    if itinerary and difference:
        itinerary[-1]["estimated_cost"] += difference
    return itinerary


def _place_ref(place: dict) -> dict:
    return {
        "name": place["name"],
        "slug": place.get("slug"),
        "category": place.get("category"),
        "altitude_m": place.get("altitude_m"),
        "image_url": place.get("image_url"),
    }


def _travel_detail(inputs: dict, facts: dict, arriving: bool) -> str:
    destination = facts["destination"]["name"]
    distance = facts.get("distance_one_way_km")
    minutes = facts.get("travel_minutes")
    parts = []
    if distance:
        parts.append(f"About {distance:.0f} km of travel")
    if minutes:
        hours, mins = divmod(int(minutes), 60)
        parts.append(
            f"about {hours} hours {mins} minutes in normal conditions" if hours
            else f"about {mins} minutes in normal conditions"
        )
    if facts.get("segments"):
        route_names = " → ".join(
            [facts["segments"][0]["from_place"]]
            + [s["to_place"] for s in facts["segments"]]
        )
        parts.append(f"route: {route_names}")
    detail = ", ".join(parts)
    if detail:
        detail = detail[0].upper() + detail[1:] + ". "
    detail += f"Arrive in {destination}, check in at the hotel, and spend the evening at the bazaar and exploring nearby."
    return detail


# ---------- Database se asal data ikattha karna ----------

def _published_destination(db: Session, slug: str) -> Destination:
    destination = db.scalar(
        select(Destination)
        .where(
            Destination.slug == slug,
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
        .options(selectinload(Destination.district), selectinload(Destination.parent))
    )
    if destination is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return destination


def _destination_dict(place: Destination) -> dict:
    return {
        "id": place.id,
        "name": place.name,
        "slug": place.slug,
        "category": place.category,
        "altitude_m": place.altitude_m,
        "best_season": place.best_season,
        "family_suitable": place.family_suitable,
        "restrictions": place.restrictions,
        "mobile_coverage": place.mobile_coverage,
        "entry_fee": place.entry_fee,
        "image_url": place.image_url,
        "district_name": place.district.name if place.district else None,
        "latitude": place.latitude,
        "longitude": place.longitude,
    }


def _route_path(db: Session, origin: Destination | None, start_place: str,
                destination: Destination) -> list[RoadSegment] | None:
    """Route segments ke graph par start se destination tak ka rasta.

    Segments dono taraf chalte hain (jana aur aana ek hi rasta hai).
    Rasta na mile to None — phir fasla haversine andaze se banta hai,
    aur jawab mein saaf likha hota hai ke ye andaza hai.
    """
    segments = db.scalars(
        select(RoadSegment)
        .join(Route, RoadSegment.route_id == Route.id)
        .where(Route.is_published.is_(True))
        .order_by(RoadSegment.route_id, RoadSegment.sort_order)
    ).all()
    if not segments:
        return None

    def node(place_name: str, destination_id: int | None):
        return ("dest", destination_id) if destination_id else ("place", place_name.lower())

    graph: dict = {}
    name_to_node: dict[str, tuple] = {}
    for segment in segments:
        left = node(segment.from_place, segment.from_destination_id)
        right = node(segment.to_place, segment.to_destination_id)
        graph.setdefault(left, []).append((right, segment))
        graph.setdefault(right, []).append((left, segment))
        name_to_node.setdefault(segment.from_place.lower(), left)
        name_to_node.setdefault(segment.to_place.lower(), right)

    if origin is not None:
        start_node = ("dest", origin.id)
        if start_node not in graph:
            start_node = name_to_node.get(origin.name.lower())
    else:
        start_node = name_to_node.get(start_place.strip().lower())
    end_node = ("dest", destination.id)
    if end_node not in graph:
        end_node = name_to_node.get(destination.name.lower())
    if start_node is None or end_node is None:
        return None
    if start_node == end_node:
        return []

    # Breadth-first search: sab se kam hisso wala rasta.
    queue = deque([start_node])
    came_from: dict = {start_node: None}
    while queue:
        current = queue.popleft()
        if current == end_node:
            break
        for neighbour, segment in graph.get(current, []):
            if neighbour not in came_from:
                came_from[neighbour] = (current, segment)
                queue.append(neighbour)
    if end_node not in came_from:
        return None

    path: list[RoadSegment] = []
    cursor = end_node
    while came_from[cursor] is not None:
        previous, segment = came_from[cursor]
        path.append(segment)
        cursor = previous
    path.reverse()
    return path


def _oriented_segments(db: Session, path: list[RoadSegment],
                       destination: Destination) -> list[dict]:
    """Path ke segments safar ki simt mein, verified status ke saath."""
    statuses = segment_statuses(db, [s.id for s in path])
    oriented: list[dict] = []
    # Simt pehchanne ke liye: pehla segment woh hai jis ka ek sira
    # destination nahi hai; aam tor par path pehle hi tartib mein hai,
    # lekin har segment ka from/to ulta bhi ho sakta hai.
    previous_place: str | None = None
    for index, segment in enumerate(path):
        from_place, to_place = segment.from_place, segment.to_place
        if previous_place is not None and from_place.lower() != previous_place.lower():
            from_place, to_place = to_place, from_place
        elif index == 0 and len(path) > 1:
            nxt = path[1]
            next_places = {nxt.from_place.lower(), nxt.to_place.lower()}
            if from_place.lower() in next_places and to_place.lower() not in next_places:
                from_place, to_place = to_place, from_place
        status = statuses.get(segment.id, {})
        oriented.append({
            "id": segment.id,
            "from_place": from_place,
            "to_place": to_place,
            "distance_km": segment.distance_km,
            "travel_minutes": segment.travel_minutes,
            "vehicle_suitability": segment.vehicle_suitability,
            "seasonal_note": segment.seasonal_note,
            "current_status": status.get("current_status", "unknown"),
            "stale": status.get("stale", False),
            "last_verified_at": (
                status["last_verified_at"].isoformat()
                if status.get("last_verified_at") else None
            ),
        })
        previous_place = to_place
    return oriented


def _origin_coordinates(db: Session, inputs: dict) -> tuple[float, float] | None:
    if inputs.get("origin_slug"):
        origin = db.scalar(
            select(Destination).where(
                Destination.slug == inputs["origin_slug"],
                Destination.status == "published",
                Destination.deleted_at.is_(None),
            )
        )
        if origin is not None:
            return origin.latitude, origin.longitude
    key = inputs["start_place"].strip().lower()
    if key in KNOWN_ORIGINS:
        return KNOWN_ORIGINS[key]
    place = db.scalar(
        select(Destination).where(
            func.lower(Destination.name) == key,
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
    )
    if place is not None:
        return place.latitude, place.longitude
    return None


def _fare_guide(db: Session) -> list[TransportFare]:
    return db.scalars(
        select(TransportFare).where(
            TransportFare.operator_id.is_(None),
            TransportFare.status == "published",
            TransportFare.deleted_at.is_(None),
        )
    ).all()


def _fare_between(fares: list[TransportFare], from_ids: set[int],
                  to_id: int) -> dict | None:
    """Fare guide mein do jaghon ke darmiyan ka kiraya (dono simt)."""
    for fare in fares:
        forward = fare.from_destination_id in from_ids and fare.to_destination_id == to_id
        backward = fare.to_destination_id in from_ids and fare.from_destination_id == to_id
        if (forward or backward) and fare.fare_min and fare.fare_max:
            return {
                "amount": _round_hundred((fare.fare_min + fare.fare_max) / 2),
                "basis": "fare guide, indicative",
                "label": f"{fare.from_place} to {fare.to_place} jeep",
            }
    return None


def _attraction_pool(db: Session, destination: Destination) -> list[dict]:
    """Destination ki apni attractions aur qareebi jaghein."""
    others = db.scalars(
        select(Destination)
        .where(
            Destination.id != destination.id,
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
        .options(selectinload(Destination.district))
    ).all()
    pool: list[dict] = []
    for place in others:
        distance = haversine_km(
            destination.latitude, destination.longitude,
            place.latitude, place.longitude,
        )
        is_attraction = place.parent_id == destination.id
        is_parent = destination.parent_id == place.id
        is_sibling = (
            destination.parent_id is not None
            and place.parent_id == destination.parent_id
        )
        if is_attraction or is_parent or is_sibling or distance <= 70:
            entry = _destination_dict(place)
            entry["distance_km"] = round(distance, 1)
            entry["is_attraction"] = is_attraction or is_sibling
            pool.append(entry)
    pool.sort(key=lambda p: (0 if p["is_attraction"] else 1, p["distance_km"]))
    return pool[:12]


def _hotel_prices(db: Session, destination: Destination) -> tuple[list[int], str | None]:
    """Destination (ya us ki bari jagah) ke hotels ki indicative qeematein."""
    candidates = [destination]
    parent = destination.parent
    if parent is not None and parent.status == "published" and (
        parent.deleted_at is None
    ):
        candidates.append(parent)
    for place in candidates:
        hotels = db.scalars(
            select(Hotel)
            .where(
                Hotel.destination_id == place.id,
                Hotel.status == "published",
                Hotel.deleted_at.is_(None),
            )
            .options(selectinload(Hotel.rooms))
        ).all()
        prices: list[int] = []
        for hotel in hotels:
            room_prices = [
                room.price_normal
                for room in hotel.rooms
                if room.status == "published" and room.deleted_at is None
                and room.price_normal
            ]
            if room_prices:
                prices.extend(room_prices)
            elif hotel.price_min:
                prices.append(hotel.price_min)
        if prices:
            return prices, place.name
    return [], None


def _active_advisories(db: Session, destination: Destination) -> list[dict]:
    conditions = [
        Advisory.destination_id == destination.id,
        (Advisory.district_id.is_(None)) & (Advisory.destination_id.is_(None)),
    ]
    if destination.district_id:
        conditions.append(
            (Advisory.district_id == destination.district_id)
            & (Advisory.destination_id.is_(None))
        )
    advisories = db.scalars(
        select(Advisory).where(
            Advisory.status == "published",
            Advisory.deleted_at.is_(None),
            or_(*conditions),
        )
    ).all()
    result = []
    for advisory in advisories:
        if not is_active(advisory):
            continue
        if advisory.destination_id == destination.id:
            scope = destination.name
        elif advisory.district_id:
            scope = destination.district.name if destination.district else "District"
        else:
            scope = "All of Hazara"
        result.append({
            "id": advisory.id,
            "title": advisory.title,
            "body": advisory.body,
            "severity": advisory.severity,
            "advisory_type": advisory.advisory_type,
            "scope_label": scope,
            "source": advisory.source,
        })
    severity_order = {"danger": 0, "warning": 1, "caution": 2, "info": 3}
    result.sort(key=lambda a: severity_order.get(a["severity"], 4))
    return result


def _collect_facts(db: Session, inputs: dict) -> dict:
    destination = _published_destination(db, inputs["destination_slug"])
    origin = None
    if inputs.get("origin_slug"):
        origin = db.scalar(
            select(Destination).where(
                Destination.slug == inputs["origin_slug"],
                Destination.status == "published",
                Destination.deleted_at.is_(None),
            )
        )
    else:
        origin = db.scalar(
            select(Destination).where(
                func.lower(Destination.name) == inputs["start_place"].strip().lower(),
                Destination.status == "published",
                Destination.deleted_at.is_(None),
            )
        )

    path = _route_path(db, origin, inputs["start_place"], destination)
    segments = _oriented_segments(db, path, destination) if path else []
    distance: float | None = None
    travel_minutes: int | None = None
    if path:
        if all(s.distance_km for s in path):
            distance = round(sum(s.distance_km for s in path), 1)
            distance_basis = "The distance is based on the actual route segment data (approximately)."
        else:
            distance_basis = ""
        if all(s.travel_minutes for s in path):
            travel_minutes = sum(s.travel_minutes for s in path)
    if distance is None:
        coords = _origin_coordinates(db, inputs)
        if coords is not None:
            straight = haversine_km(
                coords[0], coords[1], destination.latitude, destination.longitude
            )
            distance = round(straight * ROAD_FACTOR, 1)
            distance_basis = (
                "The distance is estimated from a straight line (with a road "
                "factor); the actual road may be longer."
            )
        else:
            distance_basis = "The distance from the start place is not known."

    fares = _fare_guide(db)
    base_ids = {destination.id}
    if destination.parent_id:
        base_ids.add(destination.parent_id)

    pool = _attraction_pool(db, destination)
    ordered = order_attractions(pool, inputs["travel_type"], inputs["children"])
    needed = inputs["days"] - 2 if inputs["days"] > 2 else 1
    scheduled = ordered[:needed]
    for attraction in scheduled:
        fare = _fare_between(fares, base_ids, attraction["id"])
        if fare:
            attraction["fare_amount"] = fare["amount"]
            attraction["fare_basis"] = fare["basis"]
        elif attraction["distance_km"] >= 4 or attraction["category"] in ("lake", "pass"):
            attraction["fare_amount"] = LOCAL_JEEP_ESTIMATE
            attraction["fare_basis"] = "estimate"
        else:
            attraction["fare_amount"] = 0
            attraction["fare_basis"] = "on foot / nearby"

    # Destination tak khud jeep track ho aur gaari apni car/public ho to
    # aakhri hisse ki jeep alag se hisaab mein aati hai.
    access_fare = None
    jeep_needed = any(
        s["vehicle_suitability"] in ("jeep", "4x4") for s in segments
    ) or destination.category in ("lake", "pass")
    if jeep_needed and inputs["vehicle"] in ("own_car", "public"):
        fare = _fare_between(fares, base_ids - {destination.id} or base_ids,
                             destination.id)
        if fare:
            access_fare = fare
        else:
            access_fare = {
                "amount": LOCAL_JEEP_ESTIMATE,
                "basis": "estimate",
                "label": f"Local jeep to {destination.name}",
            }

    hotel_prices, hotel_place = _hotel_prices(db, destination)
    advisories = _active_advisories(db, destination)

    warnings: list[dict] = []
    for segment in segments:
        status = segment["current_status"]
        if status in ("closed", "restricted", "difficult"):
            warnings.append({
                "level": "danger" if status == "closed" else "warning",
                "title": f"{segment['from_place']} → {segment['to_place']}: {status}",
                "detail": "This is based on a verified road report. Check the "
                          "road status again before you travel.",
            })
        if segment["seasonal_note"]:
            warnings.append({
                "level": "caution",
                "title": f"{segment['from_place']} → {segment['to_place']}",
                "detail": segment["seasonal_note"],
            })
        if (
            segment["vehicle_suitability"] in ("jeep", "4x4")
            and inputs["vehicle"] == "own_car"
        ):
            warnings.append({
                "level": "caution",
                "title": f"{segment['from_place']} → {segment['to_place']} is a jeep track",
                "detail": "Do not take your own car here; the local jeep cost "
                          "is included in the plan.",
            })
    if segments and all(s["current_status"] == "unknown" for s in segments):
        warnings.append({
            "level": "info",
            "title": "No recent verified road information",
            "detail": "There is no recent verified report for this route. "
                      "Before setting off, be sure to check the road status "
                      "page and local information — this plan is not based "
                      "on old reports.",
        })
    for advisory in advisories:
        if advisory["severity"] in ("warning", "danger"):
            warnings.append({
                "level": advisory["severity"],
                "title": advisory["title"],
                "detail": advisory["body"],
            })
    if destination.family_suitable is False and inputs["children"] > 0:
        warnings.append({
            "level": "warning",
            "title": f"{destination.name} is not listed as suitable for children",
            "detail": "According to the platform's information, this place "
                      "is not suitable for families/children. Choose another "
                      "destination with children, or confirm the details first.",
        })
    entry_fee_text = destination.entry_fee
    if entry_fee_text and parse_entry_fee(entry_fee_text) is None:
        warnings.append({
            "level": "info",
            "title": "Entry fee not included in the estimate",
            "detail": f"The information lists the entry fee as: \"{entry_fee_text}\". "
                      "As no clear amount is known, this cost has not been "
                      "added to the total.",
        })

    return {
        "destination": _destination_dict(destination),
        "destination_id": destination.id,
        "segments": segments,
        "distance_one_way_km": distance,
        "distance_basis": distance_basis,
        "travel_minutes": travel_minutes,
        "scheduled_attractions": scheduled,
        "access_fare": access_fare,
        "hotel_prices": hotel_prices,
        "hotel_price_place": hotel_place,
        "advisories": advisories,
        "warnings": warnings,
    }


def build_plan(db: Session, plan_in: PlanIn) -> dict:
    """Poora plan: itinerary, budget, comparison aur warnings."""
    inputs = plan_in.model_dump()
    facts = _collect_facts(db, inputs)
    level = inputs["accommodation_level"]
    budget = calculate_budget(inputs, facts, level)
    comparison = {
        name: calculate_budget(inputs, facts, name)
        for name in ("economy", "standard", "premium")
    }
    itinerary = build_itinerary(inputs, facts, budget)

    budget_pkr = inputs.get("budget_pkr")
    over_budget = budget_pkr is not None and budget["total"] > budget_pkr
    suggestions: list[str] = []
    if over_budget:
        if level != "economy":
            suggestions.append(
                f"At the Economy stay level, this same plan comes to about "
                f"Rs {comparison['economy']['total']:,}."
            )
        if inputs["days"] > 2:
            fewer = dict(inputs, days=inputs["days"] - 1)
            fewer_facts = dict(facts)
            fewer_facts["scheduled_attractions"] = facts["scheduled_attractions"][:-1]
            fewer_total = calculate_budget(fewer, fewer_facts, level)["total"]
            suggestions.append(
                f"With one day fewer, the estimate would come to about Rs {fewer_total:,}."
            )
        if inputs["vehicle"] == "rented_jeep":
            suggestions.append(
                "With your own vehicle, the rented jeep cost is replaced "
                "by fuel and the total drops considerably."
            )
        if not suggestions:
            suggestions.append(
                "Reduce the number of days or choose a nearer destination "
                "— food and stay are the biggest costs."
            )

    destination = facts["destination"]
    return {
        "inputs": inputs,
        "title": (
            f"{inputs['days']}-day {destination['name']} trip — from "
            f"{inputs['start_place']}"
        ),
        "destination": {
            key: destination[key]
            for key in (
                "name", "slug", "category", "altitude_m", "best_season",
                "image_url", "district_name",
            )
        },
        "route": {
            "distance_one_way_km": facts["distance_one_way_km"],
            "round_trip_km": (
                round(facts["distance_one_way_km"] * 2, 1)
                if facts["distance_one_way_km"] else None
            ),
            "travel_minutes": facts["travel_minutes"],
            "distance_basis": facts["distance_basis"],
            "segments": facts["segments"],
        },
        "itinerary": itinerary,
        "budget": budget,
        "comparison": {
            name: {"total": value["total"], "per_person": value["per_person"]}
            for name, value in comparison.items()
        },
        "budget_pkr": budget_pkr,
        "over_budget": over_budget,
        "suggestions": suggestions,
        "warnings": facts["warnings"],
        "advisories": facts["advisories"],
        "assumptions": [
            "This plan is built from deterministic rules and the platform's real data, not AI.",
            "Prices are indicative estimates; the hotel and driver will confirm the exact price.",
            f"Fuel is assumed at Rs {FUEL_PRICE_PKR} per litre; the pump price may differ.",
            "Road status comes only from verified reports; where there is no recent report, the plan says so clearly.",
        ],
    }



# ---------- Typed responses (agent-ready contract) ----------
# Ye models jawab ki shakal bandh dete hain taake frontend aur kal ke
# AI agents dono ek pakke contract par bharosa kar sakein. Shakal wahi
# hai jo pehle dict se jaati thi — koi field nahi badla.

class BudgetLineOut(BaseModel):
    key: str
    label: str
    amount: int
    # Har line ki bunyaad: fare_guide / indicative_hotel_price /
    # destination_data / estimate / included / not_included.
    basis: str
    detail: str


class BudgetOut(BaseModel):
    model_config = ConfigDict(extra="allow")

    level: StayLevel
    lines: list[BudgetLineOut]
    total: int
    per_person: int
    rooms: int
    nights: int


class BudgetComparisonOut(BaseModel):
    total: int
    per_person: int


class PlanWarningOut(BaseModel):
    level: str
    title: str
    detail: str


class PlanAdvisoryOut(BaseModel):
    id: int
    title: str
    body: str
    severity: str
    advisory_type: str
    scope_label: str
    source: str | None = None


class PlanSegmentOut(BaseModel):
    id: int
    from_place: str
    to_place: str
    distance_km: float | None = None
    travel_minutes: int | None = None
    vehicle_suitability: str
    seasonal_note: str | None = None
    # Sirf verified reports se; taaza khabar na ho to "unknown".
    current_status: str
    stale: bool
    last_verified_at: str | None = None


class PlanRouteOut(BaseModel):
    distance_one_way_km: float | None = None
    round_trip_km: float | None = None
    travel_minutes: int | None = None
    distance_basis: str
    segments: list[PlanSegmentOut] = []


class PlanDestinationOut(BaseModel):
    name: str
    slug: str
    category: str | None = None
    altitude_m: int | None = None
    best_season: str | None = None
    image_url: str | None = None
    district_name: str | None = None


class PlanPlaceRefOut(BaseModel):
    name: str
    slug: str | None = None
    category: str | None = None
    altitude_m: int | None = None
    image_url: str | None = None


class ItineraryDayOut(BaseModel):
    model_config = ConfigDict(extra="allow")

    day: int
    title: str
    detail: str
    places: list[PlanPlaceRefOut]
    notes: list[str]
    estimated_cost: int


class PlanOut(BaseModel):
    model_config = ConfigDict(extra="allow")

    inputs: PlanIn
    title: str
    destination: PlanDestinationOut
    route: PlanRouteOut
    itinerary: list[ItineraryDayOut]
    budget: BudgetOut
    comparison: dict[StayLevel, BudgetComparisonOut]
    budget_pkr: int | None = None
    over_budget: bool
    suggestions: list[str]
    warnings: list[PlanWarningOut]
    advisories: list[PlanAdvisoryOut]
    assumptions: list[str]


class BudgetDestinationOut(BaseModel):
    name: str
    slug: str
    district_name: str | None = None


class BudgetRouteOut(BaseModel):
    distance_one_way_km: float | None = None
    round_trip_km: float | None = None
    distance_basis: str


class BudgetResponseOut(BaseModel):
    inputs: PlanIn
    destination: BudgetDestinationOut
    route: BudgetRouteOut
    budget: BudgetOut
    comparison: dict[StayLevel, BudgetComparisonOut]
    budget_pkr: int | None = None
    over_budget: bool
    warnings: list[PlanWarningOut]


class SharedTripOut(BaseModel):
    title: str
    inputs: PlanIn
    result: PlanOut
    total_estimated: int
    created_at: datetime
    shared: bool


class TripDestinationOut(BaseModel):
    name: str
    slug: str


class TripSummaryOut(BaseModel):
    id: int
    title: str
    destination: TripDestinationOut | None = None
    inputs: PlanIn
    total_estimated: int
    share_token: str | None = None
    created_at: datetime


class TripOut(TripSummaryOut):
    result: PlanOut


class ShareTokenOut(BaseModel):
    share_token: str


# ---------- APIs ----------

router = APIRouter(prefix="/planner", tags=["planner"])
trips_router = APIRouter(prefix="/auth/me/trips", tags=["trips"])


@router.post(
    "/plan",
    response_model=PlanOut,
    summary="Build a deterministic day-by-day trip plan and budget",
    description=(
        "Public (guest allowed, rate limited). This is a rule-based "
        "planner, not AI: the same inputs always give the same plan, "
        "built from published destinations, route segments, the fare "
        "guide and indicative hotel prices. Every budget line states its "
        "basis (fare_guide, indicative_hotel_price, destination_data, "
        "estimate, included or not_included); unknown costs are left out "
        "with a warning instead of being invented. Segment "
        "current_status is verified-only and may be 'unknown'. "
        "Example values are illustrative."
    ),
    responses={200: {"description": "Day-by-day plan with budget", "content": {"application/json": {"example":
        {"title": "3-day Naran trip — from Islamabad",
         "destination": {"name": "Naran", "slug": "naran", "category": "town"},
         "route": {"distance_one_way_km": 260.0, "round_trip_km": 520.0,
                   "distance_basis": "Illustrative example only.", "segments": []},
         "itinerary": [{"day": 1, "title": "Islamabad to Naran", "detail": "Example.",
                        "places": [], "notes": [], "estimated_cost": 20000}],
         "budget": {"level": "standard", "total": 60000, "per_person": 30000,
                    "rooms": 1, "nights": 2,
                    "lines": [{"key": "travel", "label": "Fuel", "amount": 12000,
                               "basis": "estimate", "detail": "Example line."}]},
         "comparison": {"economy": {"total": 45000, "per_person": 22500},
                        "standard": {"total": 60000, "per_person": 30000},
                        "premium": {"total": 90000, "per_person": 45000}},
         "budget_pkr": None, "over_budget": False, "suggestions": [],
         "warnings": [], "advisories": [], "assumptions": ["Example only."]}
    }}}},
)
def create_plan(data: PlanIn, request: Request, db: Session = Depends(get_db)):
    """Guest bhi plan bana sakta hai; save karne ke liye login chahiye."""
    plan_limiter.check(client_ip(request))
    return build_plan(db, data)


@router.post(
    "/budget",
    response_model=BudgetResponseOut,
    summary="Budget-only estimate with economy/standard/premium comparison",
    description=(
        "Public (guest allowed, rate limited). Same deterministic rules "
        "and per-line basis labels as POST /planner/plan, without the "
        "itinerary. Totals are estimates in PKR; hotels and drivers "
        "confirm final prices. Example values are illustrative."
    ),
    responses={200: {"description": "Budget estimate", "content": {"application/json": {"example":
        {"destination": {"name": "Naran", "slug": "naran", "district_name": "Mansehra"},
         "route": {"distance_one_way_km": 260.0, "round_trip_km": 520.0,
                   "distance_basis": "Illustrative example only."},
         "budget": {"level": "standard", "total": 60000, "per_person": 30000,
                    "rooms": 1, "nights": 2, "lines": []},
         "comparison": {"economy": {"total": 45000, "per_person": 22500},
                        "standard": {"total": 60000, "per_person": 30000},
                        "premium": {"total": 90000, "per_person": 45000}},
         "budget_pkr": None, "over_budget": False, "warnings": []}
    }}}},
)
def create_budget(data: PlanIn, request: Request, db: Session = Depends(get_db)):
    """Sirf budget ka quick hisaab, itinerary ke baghair."""
    plan_limiter.check(client_ip(request))
    inputs = data.model_dump()
    facts = _collect_facts(db, inputs)
    comparison = {
        name: calculate_budget(inputs, facts, name)
        for name in ("economy", "standard", "premium")
    }
    budget = comparison[inputs["accommodation_level"]]
    budget_pkr = inputs.get("budget_pkr")
    return {
        "inputs": inputs,
        "destination": {
            key: facts["destination"][key]
            for key in ("name", "slug", "district_name")
        },
        "route": {
            "distance_one_way_km": facts["distance_one_way_km"],
            "round_trip_km": (
                round(facts["distance_one_way_km"] * 2, 1)
                if facts["distance_one_way_km"] else None
            ),
            "distance_basis": facts["distance_basis"],
        },
        "budget": budget,
        "comparison": {
            name: {"total": value["total"], "per_person": value["per_person"]}
            for name, value in comparison.items()
        },
        "budget_pkr": budget_pkr,
        "over_budget": budget_pkr is not None and budget["total"] > budget_pkr,
        "warnings": facts["warnings"],
    }


@router.get(
    "/shared/{token}",
    response_model=SharedTripOut,
    summary="Read a shared trip plan by its share token",
    description=(
        "Public read for anyone holding the unguessable share token "
        "(rate limited). Read-only: a shared plan cannot be changed "
        "through this endpoint. Unknown or revoked tokens return 404."
    ),
    responses={404: {"description": "Share link not found", "content": {"application/json": {"example": {"detail": "This share link was not found"}}}}},
)
def shared_trip(token: str, request: Request, db: Session = Depends(get_db)):
    """Share link wala plan — sirf parhna, badalna nahi."""
    shared_limiter.check(f"shared:{client_ip(request)}")
    trip = db.scalar(select(Trip).where(Trip.share_token == token))
    if trip is None:
        raise HTTPException(status_code=404, detail="This share link was not found")
    return {
        "title": trip.title,
        "inputs": trip.inputs,
        "result": trip.result,
        "total_estimated": trip.total_estimated,
        "created_at": trip.created_at,
        "shared": True,
    }


def _trip_summary(trip: Trip) -> dict:
    return {
        "id": trip.id,
        "title": trip.title,
        "destination": (
            {"name": trip.destination.name, "slug": trip.destination.slug}
            if trip.destination else None
        ),
        "inputs": trip.inputs,
        "total_estimated": trip.total_estimated,
        "share_token": trip.share_token,
        "created_at": trip.created_at,
    }


def _own_trip(db: Session, user: User, trip_id: int) -> Trip:
    """Dusre user ka trip nazar hi nahi aata (404), hai ya nahi ye bhi nahi."""
    trip = db.scalar(
        select(Trip).where(Trip.id == trip_id, Trip.user_id == user.id)
    )
    if trip is None:
        raise HTTPException(status_code=404, detail="Trip not found")
    return trip


@trips_router.post("", response_model=TripOut, status_code=201, summary="Save a trip plan (login required)")
def save_trip(
    data: SaveTripIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Plan save karta hai. Result server khud dobara banata hai — client
    ke bheje hue number par bharosa nahi kiya jata."""
    save_limiter.check(f"user:{user.id}")
    result = build_plan(db, data.inputs)
    destination = _published_destination(db, data.inputs.destination_slug)
    trip = Trip(
        user_id=user.id,
        destination_id=destination.id,
        title=(data.title or result["title"]).strip(),
        inputs=data.inputs.model_dump(),
        result=result,
        total_estimated=result["budget"]["total"],
        share_token=secrets.token_urlsafe(24) if data.share else None,
    )
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return {**_trip_summary(trip), "result": trip.result}


@trips_router.get("", response_model=list[TripSummaryOut], summary="List my saved trip plans")
def list_trips(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    trips = db.scalars(
        select(Trip)
        .where(Trip.user_id == user.id)
        .options(selectinload(Trip.destination))
        .order_by(Trip.created_at.desc(), Trip.id.desc())
        .limit(100)
    ).all()
    return [_trip_summary(trip) for trip in trips]


@trips_router.get("/{trip_id}", response_model=TripOut, summary="Get one of my saved trip plans")
def get_trip(
    trip_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = _own_trip(db, user, trip_id)
    return {**_trip_summary(trip), "result": trip.result}


@trips_router.delete("/{trip_id}", status_code=204)
def delete_trip(
    trip_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = _own_trip(db, user, trip_id)
    db.delete(trip)
    db.commit()


@trips_router.post("/{trip_id}/share", response_model=ShareTokenOut, summary="Create or return the share token for my trip")
def share_trip(
    trip_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = _own_trip(db, user, trip_id)
    if not trip.share_token:
        trip.share_token = secrets.token_urlsafe(24)
        db.commit()
        db.refresh(trip)
    return {"share_token": trip.share_token}


@trips_router.delete("/{trip_id}/share", status_code=204)
def unshare_trip(
    trip_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    trip = _own_trip(db, user, trip_id)
    trip.share_token = None
    db.commit()
