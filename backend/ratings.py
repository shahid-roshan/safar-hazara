"""Review rating ka hisaab (Module 8).

Average sirf APPROVED reviews se banta hai. Review ek bhi na ho to
average None hai — frontend wahan "abhi koi review nahi" likhta hai,
farzi sitaare kahin nahi dikhte. List ke liye saari ratings ek hi
query mein aati hain taake har card par alag query na chale (N+1).
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Destination, Hotel, Review


def rating_summary(db: Session, *, destination_id=None, hotel_id=None) -> dict:
    """Ek jagah/hotel ki asal rating: average aur ginti.

    Approved review ek bhi na ho to average None hai — frontend wahan
    "abhi koi review nahi" likhta hai, farzi number nahi dikhata.
    """
    if (destination_id is None) == (hotel_id is None):
        raise ValueError("rating_summary needs exactly one of destination or hotel")
    query = select(func.avg(Review.rating), func.count()).where(
        Review.status == "approved"
    )
    if destination_id is not None:
        query = query.where(Review.destination_id == destination_id)
    else:
        query = query.where(Review.hotel_id == hotel_id)
    average, count = db.execute(query).one()
    return {
        "rating_average": round(float(average), 2) if count else None,
        "rating_count": int(count or 0),
    }


def attach_destination_ratings(db: Session, places: list[Destination]) -> None:
    """List ke liye saari ratings ek hi query mein (N+1 se bachao)."""
    if not places:
        return
    rows = db.execute(
        select(Review.destination_id, func.avg(Review.rating), func.count())
        .where(
            Review.status == "approved",
            Review.destination_id.in_([place.id for place in places]),
        )
        .group_by(Review.destination_id)
    ).all()
    by_id = {row[0]: (round(float(row[1]), 2), int(row[2])) for row in rows}
    for place in places:
        average, count = by_id.get(place.id, (None, 0))
        place.rating_average = average
        place.rating_count = count


def attach_hotel_ratings(db: Session, hotels: list[Hotel]) -> None:
    if not hotels:
        return
    rows = db.execute(
        select(Review.hotel_id, func.avg(Review.rating), func.count())
        .where(
            Review.status == "approved",
            Review.hotel_id.in_([hotel.id for hotel in hotels]),
        )
        .group_by(Review.hotel_id)
    ).all()
    by_id = {row[0]: (round(float(row[1]), 2), int(row[2])) for row in rows}
    for hotel in hotels:
        average, count = by_id.get(hotel.id, (None, 0))
        hotel.rating_average = average
        hotel.rating_count = count
