"""Patient-local medication dates and UTC instants (database UTC values are naive)."""
import os
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def patient_zone(elder):
    name = getattr(elder, "timezone", None) or os.getenv("MEDIGUARD_DEFAULT_TIMEZONE")
    if not name:
        raise ValueError("Patient timezone is required; configure the elder or MEDIGUARD_DEFAULT_TIMEZONE")
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unsupported patient timezone: {name}") from exc


def local_to_utc(local_day, clock_time, zone):
    hour, minute = map(int, clock_time.split(":"))
    wall = datetime.combine(local_day, time(hour, minute))
    # Fold 0 selects the first occurrence of ambiguous time. Advance through
    # nonexistent spring-forward times until the first valid local minute.
    for _ in range(181):
        aware = wall.replace(tzinfo=zone, fold=0)
        utc = aware.astimezone(timezone.utc)
        if utc.astimezone(zone).replace(tzinfo=None) == wall:
            return utc.replace(tzinfo=None)
        wall += timedelta(minutes=1)
    raise ValueError("Could not resolve local medication time")


def local_day_bounds_utc(local_day, zone):
    return local_to_utc(local_day, "00:00", zone), local_to_utc(local_day + timedelta(days=1), "00:00", zone)


def patient_today(elder, now_utc=None):
    instant = now_utc or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(patient_zone(elder)).date()
