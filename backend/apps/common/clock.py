"""Heure de saisie (lot 26.1, E81).

Une saisie faite hors-ligne sur le téléphone est rejouée plus tard par la synchronisation : les
services qui datent une saisie (chronomètre, tâche, consignation, début et fin réels, signature,
DI) lisent `clock.now()`, qui rend l'heure imposée par `clock.at(moment)` pendant le rejeu, sinon
l'heure courante."""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime

from django.utils import timezone

_forced: ContextVar[datetime | None] = ContextVar("gmao_clock", default=None)


def now() -> datetime:
    return _forced.get() or timezone.now()


@contextmanager
def at(moment: datetime):
    token = _forced.set(moment)
    try:
        yield moment
    finally:
        _forced.reset(token)
