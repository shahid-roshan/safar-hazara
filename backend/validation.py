"""Chhoti mushtarika validation madad (har module yahin se leta hai).

Yahan sirf woh check hain jo kai jagah ek jaisay chahiyein: search ke
LIKE pattern se wildcard hatana, tasveer/evidence ke address ki shakal,
aur Pakistan ki tareekh. Module-specific validation apne module mein
hi rehti hai.
"""

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

# Search mein user ka likha % ya _ wildcard na ban jaye — woh harf
# khud hi dhoondha jaye. Backslash escape hai, is liye query mein
# escape="\\" lazmi likhna hai.
def like_pattern(term: str) -> str:
    escaped = (
        term.strip().lower()
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )
    return f"%{escaped}%"


# Tasveer ka address: apni site ka path (/naran.jpg) ya poora http(s)
# address. javascript:/data: jaisi shakal kabhi qabool nahi.
_IMAGE_URL_PATTERN = re.compile(r"^(?:/[^\s\"'<>]+|https?://[^\s\"'<>]+)$")
_HTTP_URL_PATTERN = re.compile(r"^https?://[^\s\"'<>]+$")


def check_image_url(value: str | None) -> str | None:
    if value and not _IMAGE_URL_PATTERN.match(value):
        raise ValueError(
            "Tasveer ka address theek likhein, masalan /naran.jpg ya https://..."
        )
    return value


def check_http_url(value: str | None) -> str | None:
    if value and not _HTTP_URL_PATTERN.match(value):
        raise ValueError("Link poora http:// ya https:// se shuru hona chahiye")
    return value


def pk_today() -> date:
    """Pakistan ki aaj ki tareekh.

    Server (Vercel) UTC par chalta hai; wahan ki date.today() Pakistan
    ki aadhi raat ke baad bhi kal ki tareekh de sakti hai, is liye
    check-in/safar ki tareekh hamesha Asia/Karachi se naapi jati hai.
    """
    return datetime.now(ZoneInfo("Asia/Karachi")).date()
