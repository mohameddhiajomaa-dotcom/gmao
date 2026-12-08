"""Jeu de démonstration du lot 29.1 (E85) : prédictif.

Le jeu de surveillance (lot 27.2) ne se rejoue pas sur une base existante : la seconde dérive est
donc posée ici, sur les relevés déjà en place. La température de refoulement du compresseur
CP-01 monte de 86 à 97 °C sur les 30 derniers jours (relevés réécrits sur place, état recalculé ;
le dernier relevé, à 97 °C, a déjà ouvert son alerte) : elle atteindra l'alarme (105 °C) dans
≈ 3 semaines. La vibration de la presse PR-400, déjà en alarme, montre « seuil atteint ». Puis
les prédictions de toutes les machines. Rejouable (repère)."""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset, NodeType
from apps.core.models import Organisation
from apps.monitoring.models import Measurement, MeasurementPoint
from apps.monitoring.services import points, predictive

FLAG = "demo_predictive"
DRIFT_DAYS = 30
RISE = 11.0  # °C


def seed_predictive(org: Organisation) -> str:
    if (org.settings or {}).get(FLAG):
        return "prédictif : déjà en place"
    with transaction.atomic():
        drifted = _compressor_drift(org)
        machines = list(
            Asset.objects.filter(site__organisation=org, node_type=NodeType.MACHINE).exclude(
                status="DECOMMISSIONED"
            )
        )
        count = predictive.run_machines(machines)
        org.settings = {**(org.settings or {}), FLAG: True}
        org.save(update_fields=["settings"])
    return f"prédictif : {count} points calculés, dérive de CP-01 sur {drifted} relevés"


def _compressor_drift(org: Organisation) -> int:
    point = MeasurementPoint.objects.filter(
        organisation=org, asset__code="CP-01", code="TEMP-1"
    ).first()
    if point is None:
        return 0
    now = timezone.now()
    start = now - timedelta(days=DRIFT_DAYS)
    # Le dernier relevé (tournée, 97 °C) reste tel quel : seuls les relevés des capteurs bougent.
    rows = list(Measurement.objects.filter(point=point, measured_at__gte=start, source="API"))
    for row in rows:
        share = (row.measured_at - start) / (now - start)
        row.value = (row.value + Decimal(str(round(RISE * share, 2)))).quantize(Decimal("0.01"))
        row.status = points.status_for(point, row.value)
    Measurement.objects.bulk_update(rows, ["value", "status"], batch_size=1000)
    return len(rows)
