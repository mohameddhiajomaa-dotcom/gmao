"""Jeu de démonstration du lot 28 (E83) : santé des machines, un instantané par semaine sur
26 semaines, **reconstitué** avec les données datées (relevés, pannes, OT ouverts à la date) ;
l'usure des composants est leur usage d'aujourd'hui et le plafond « machine en panne » ne vaut
que pour aujourd'hui (le statut passé n'est pas connu). Puis l'instantané du jour. Rejouable."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import transaction

from apps.assets.models import Asset, NodeType
from apps.core.models import Organisation
from apps.monitoring.models import AssetHealthSnapshot
from apps.monitoring.services import health

FLAG = "demo_health"
WEEKS = 26


def seed_health(org: Organisation) -> str:
    if (org.settings or {}).get(FLAG):
        return "santé : déjà en place"
    zone = ZoneInfo(org.timezone or "Africa/Tunis")
    today = datetime.now(zone).date()
    machines = list(
        Asset.objects.filter(site__organisation=org, node_type=NodeType.MACHINE).exclude(
            status="DECOMMISSIONED"
        )
    )
    with transaction.atomic():
        rows = []
        for week in range(WEEKS, 0, -1):
            day = today - timedelta(weeks=week)
            moment = datetime.combine(day, time(23, 0), tzinfo=zone)
            for machine_id, result in health.compute_many(machines, as_of=moment).items():
                rows.append(
                    AssetHealthSnapshot(
                        asset_id=machine_id,
                        day=day,
                        score=result.score,
                        components={**result.components, "weights": result.weights},
                        method_version=health.METHOD_VERSION,
                    )
                )
        AssetHealthSnapshot.objects.bulk_create(rows, ignore_conflicts=True, batch_size=1000)
        health.snapshot(machines, day=today)
        org.settings = {**(org.settings or {}), FLAG: True}
        org.save(update_fields=["settings"])
    return f"santé : {len(machines)} machines, {WEEKS} semaines d'historique reconstitué"
