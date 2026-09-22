"""Time helpers. Everything user-facing is Pacific Time; UTC is kept for sorting."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Los_Angeles")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def to_pt(dt: datetime) -> datetime:
    return dt.astimezone(PT)


def iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_pt(dt: datetime) -> str:
    """e.g. 2026-09-22T01:14:07-07:00 (offset included so PST/PDT is unambiguous)."""
    return to_pt(dt).isoformat(timespec="seconds")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def pretty_pt(dt: datetime) -> str:
    """e.g. 'Tue Sep 22, 1:14 AM PDT'."""
    p = to_pt(dt)
    return p.strftime("%a %b %d, ") + p.strftime("%I:%M %p").lstrip("0") + " " + p.tzname()


def is_overnight_pt(dt: datetime) -> bool:
    """True between 11pm and 7am Pacific."""
    h = to_pt(dt).hour
    return h >= 23 or h < 7


def human_duration(seconds: float) -> str:
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds}s"
    minutes, _ = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes or not parts:
        parts.append(f"{minutes}m")
    return " ".join(parts)
