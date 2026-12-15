"""In-app notifications banane ki ek hi jagah (Module 8).

Har module (hotels, transport, roads, assistance, community) yahin se
khabar bhejta hai taake shakal aur usool har jagah ek jaisay rahein:

- Khabar sirf asal waqia par banti hai, aur sirf us user ko jati hai
  jis ka woh waqia hai. Guest request par account hi nahi hota, is liye
  in-app khabar mumkin nahi — haan, guest ne wohi email diya ho jo kisi
  account ka hai to khabar us account ko chali jati hai.
- Ye sirf app ke andar ki khabar hai. Email/SMS/WhatsApp ka dawa
  platform nahi karta (woh Phase 2 hai).
- notify() khud commit nahi karta; bulane wala apne kaam ke saath ek hi
  transaction mein commit karta hai, taake faisla aur khabar dono hon
  ya dono na hon.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Notification, User


def notify(
    db: Session,
    user_id: int | None,
    type: str,
    title: str,
    body: str,
    link: str | None = None,
) -> Notification | None:
    """Ek user ke liye khabar likhta hai (commit bulane wala karega)."""
    if user_id is None:
        return None
    note = Notification(
        user_id=user_id, type=type, title=title, body=body, link=link
    )
    db.add(note)
    return note


def notify_requester(
    db: Session,
    user_id: int | None,
    guest_email: str | None,
    type: str,
    title: str,
    body: str,
    link: str | None = None,
) -> Notification | None:
    """Booking/transport request wale ko khabar.

    Login wala user ho to seedha usi ko. Guest ho to us ke diye hue
    email se account dhoondte hain — account mil jaye to khabar wahan
    jati hai, warna koi khabar nahi banti (farzi dawa nahi karte).
    """
    if user_id is None and guest_email:
        account = db.scalar(
            select(User).where(User.email == guest_email.strip().lower())
        )
        if account is not None and account.is_active:
            user_id = account.id
    return notify(db, user_id, type, title, body, link)
