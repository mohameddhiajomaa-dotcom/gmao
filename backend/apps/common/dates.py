"""Jours ouvrés : du lundi au vendredi (week-end tunisien) ; les jours fériés viendront avec les
calendriers de la phase 2B."""

from datetime import date, timedelta


def is_business_day(day: date) -> bool:
    return day.weekday() < 5


def add_business_days(day: date, n: int) -> date:
    """Le n-ième jour ouvré après `day`."""
    current = day
    remaining = n
    while remaining > 0:
        current += timedelta(days=1)
        if is_business_day(current):
            remaining -= 1
    return current


def business_days_between(start: date, end: date) -> int:
    """Jours ouvrés après `start`, jusqu'à `end` inclus (0 si `end` ≤ `start`)."""
    count = 0
    current = start
    while current < end:
        current += timedelta(days=1)
        if is_business_day(current):
            count += 1
    return count
