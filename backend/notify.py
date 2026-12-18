"""In-app notifications banane ki ek hi jagah (Module 8).

Har module (hotels, transport, roads, assistance, community) yahin se
khabar bhejta hai taake shakal aur usool har jagah ek jaisay rahein:

- Khabar sirf asal waqia par banti hai, aur sirf us user ko jati hai
  jis ka woh waqia hai. Guest request par account hi nahi hota, is liye
  in-app khabar mumkin nahi. Guest ke likhe email se account dhoondh
  kar khabar bhejna theek nahi: koi bhi kisi aur ka email likh kar us
  ke account mein apni booking ki khabar bhej sakta tha.
- Ye sirf app ke andar ki khabar hai. Email/SMS/WhatsApp ka dawa
  platform nahi karta (woh Phase 2 hai).
- notify() khud commit nahi karta; bulane wala apne kaam ke saath ek hi
  transaction mein commit karta hai, taake faisla aur khabar dono hon
  ya dono na hon.
"""

from sqlalchemy.orm import Session

from models import Notification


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

    Sirf login wale user ko jati hai. Guest ka email sirf rabte ke
    liye record mein rehta hai; us se account dhoondh kar khabar
    nahi bhejte (koi aur ka email likhna aasan hai, aur phir us
    shakhs ko dusre ki booking ki khabar mil jati).
    """
    return notify(db, user_id, type, title, body, link)
