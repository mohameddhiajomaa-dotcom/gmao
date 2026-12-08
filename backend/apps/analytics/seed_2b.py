"""Lot 19.2 (E73) : compléments du jeu de démonstration pour les widgets de la phase 2B.

Une alerte ouverte pour « Paramètres hors tolérance » : relevé récent de la température d'huile
de la PR-250 au-dessus de son maximum (55 °C). Idempotent : rien n'est ajouté si le dernier
relevé du paramètre est déjà hors tolérance."""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.assets.models import MachineParameter, ReadingStatus
from apps.assets.services import readings
from apps.core.models import Organisation, User


@transaction.atomic
def seed_phase2b(org: Organisation) -> str:
    oil = MachineParameter.objects.filter(
        asset__site__organisation=org, asset__code="PR-250", code="T-HUILE"
    ).first()
    reader = User.objects.filter(organisation=org, email="technicien@demo.gmao").first()
    if oil is None or reader is None:
        return "phase 2B : rien à compléter"
    latest = oil.readings.order_by("-read_at").first()
    if latest is None or latest.status != ReadingStatus.OUT_OF_TOLERANCE:
        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        for hours, value in ((30, "52"), (6, "58.5")):
            readings.record_reading(
                oil, Decimal(value), user=reader, read_at=now - timedelta(hours=hours)
            )
    return "phase 2B : 1 paramètre hors tolérance"
