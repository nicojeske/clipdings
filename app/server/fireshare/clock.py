"""Time helpers for fork code. Stored datetimes are naive UTC; output is ISO-8601 with +00:00."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

# Where the group lives; the library client reads times without an offset the same way.
GROUP_ZONE = ZoneInfo('Europe/Berlin')
NIGHT_ENDS_AT = 6  # o'clock; what is earlier belongs to the Gaming night before


def utcnow():
    """Now as a naive UTC datetime (the storage convention)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def as_utc(dt):
    """Naive datetimes are read as UTC; aware ones are converted."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def iso(dt):
    dt = as_utc(dt)
    return dt.isoformat() if dt else None


def gaming_night(dt):
    """The date of the evening whose Gaming night `dt` falls into."""
    return (as_utc(dt).astimezone(GROUP_ZONE).replace(tzinfo=None) - timedelta(hours=NIGHT_ENDS_AT)).date()
