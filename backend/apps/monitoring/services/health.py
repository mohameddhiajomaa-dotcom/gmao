"""Score de santé des machines (lot 28, E83 ; SPEC 13).

Score de 0 à 100, moyenne pondérée de quatre composantes notées de 0 à 100 (une composante
absente ne compte pas : les poids des autres sont recalculés) :

- **mesures** (30) : le point relevé le plus mauvais décide (normal 100, alerte 50, alarme 0) ;
  un point sans relevé depuis 30 jours est « non relevé » ;
- **pannes** (30) : défaillances des 12 derniers mois au sens des indicateurs, 100 − 15 par panne ;
- **backlog** (20) : OT ouverts hors brouillons, 100 − 20 par correctif ouvert − 10 par autre
  OT en retard ;
- **usure** (20) : moitié âge sur 20 ans de vie de conception, moitié usure moyenne des
  composants suivis (usage ÷ durée de vie prévue).

Plafonds : un point en alarme ou une machine en panne limite le score à 39, un point en alerte
à 69.

Calcul par lot de machines (requêtes groupées par clé de racine) et à une date (`as_of`) : les
relevés, pannes et OT sont pris à cette date ; l'usure des composants est leur usage actuel."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from django.db.models import Count, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce, Substr
from django.utils import timezone

from apps.analytics.services import scope as kpi_scope
from apps.assets.models import Asset, NodeType
from apps.monitoring.models import Measurement, MeasurementPoint, PointStatus
from apps.work.models import BaseState, WorkOrder

METHOD_VERSION = "1"
WEIGHTS = {"measurements": 30, "failures": 30, "backlog": 20, "wear": 20}
DESIGN_LIFE_YEARS = 20
STALE_DAYS = 30
FAILURE_PENALTY = 15
OPEN_CORRECTIVE_PENALTY = 20
OVERDUE_PENALTY = 10
ALARM_CAP = 39
WARNING_CAP = 69
KEY = 32
STATUS_SCORE = {PointStatus.NORMAL: 100, PointStatus.WARNING: 50, PointStatus.ALARM: 0}
FINISHED = (BaseState.CLOSED, BaseState.CANCELLED)


@dataclass
class Health:
    score: int
    band: str
    components: dict
    weights: dict = field(default_factory=dict)


def band(score: int) -> str:
    """0–39 « À traiter », 40–69 « À surveiller », 70–100 « Bon état »."""
    if score < 40:
        return "CRITICAL"
    if score < 70:
        return "WATCH"
    return "GOOD"


def _key(path: str) -> str:
    return path[:KEY]


def _measurements(keys, site_ids, moment: datetime, as_of: bool) -> dict:
    rows = (
        MeasurementPoint.objects.filter(site_id__in=site_ids, is_active=True)
        .annotate(key=Substr("asset__path", 1, KEY))
        .filter(key__in=keys)
    )
    if as_of:
        latest = Measurement.objects.filter(point=OuterRef("pk"), measured_at__lte=moment).order_by(
            "-measured_at"
        )
        rows = rows.annotate(
            status_at=Subquery(latest.values("status")[:1]),
            measured_at_at=Subquery(latest.values("measured_at")[:1]),
        ).values("key", "code", "status_at", "measured_at_at")
        points = [
            (row["key"], row["code"], row["status_at"], row["measured_at_at"]) for row in rows
        ]
    else:
        points = list(rows.values_list("key", "code", "last_status", "last_measured_at"))
    limit = moment - timedelta(days=STALE_DAYS)
    grouped: dict = defaultdict(lambda: {"alarm": [], "warning": [], "normal": 0, "stale": []})
    for key, code, status, measured_at in points:
        bucket = grouped[key]
        if not status or measured_at is None or measured_at < limit:
            bucket["stale"].append(code)
        elif status == PointStatus.ALARM:
            bucket["alarm"].append(code)
        elif status == PointStatus.WARNING:
            bucket["warning"].append(code)
        else:
            bucket["normal"] += 1
    result = {}
    for key in keys:
        bucket = grouped.get(key, {"alarm": [], "warning": [], "normal": 0, "stale": []})
        fresh = len(bucket["alarm"]) + len(bucket["warning"]) + bucket["normal"]
        worst = (
            PointStatus.ALARM
            if bucket["alarm"]
            else PointStatus.WARNING
            if bucket["warning"]
            else PointStatus.NORMAL
        )
        result[key] = {
            "present": fresh > 0,
            "score": STATUS_SCORE[worst] if fresh else None,
            "alarm": sorted(bucket["alarm"]),
            "warning": sorted(bucket["warning"]),
            "normal": bucket["normal"],
            "stale": sorted(bucket["stale"]),
        }
    return result


def _failures(keys, site_ids, moment: datetime) -> dict:
    window = kpi_scope.Scope(
        site_ids=tuple(site_ids), start=moment - timedelta(days=365), end=moment
    )
    counts = dict(
        kpi_scope.failures(window)
        .annotate(key=Substr("asset__path", 1, KEY))
        .filter(key__in=keys)
        .values("key")
        .annotate(count=Count("id"))
        .values_list("key", "count")
    )
    return {
        key: {
            "present": True,
            "count": counts.get(key, 0),
            "score": max(0, 100 - FAILURE_PENALTY * counts.get(key, 0)),
        }
        for key in keys
    }


def _backlog(keys, site_ids, moment: datetime, as_of: bool) -> dict:
    rows = (
        WorkOrder.objects.filter(site_id__in=site_ids, asset__isnull=False)
        .exclude(base_state=BaseState.DRAFT)
        .annotate(key=Substr("asset__path", 1, KEY))
        .filter(key__in=keys)
    )
    if as_of:
        finished = Q(base_state__in=FINISHED) & Q(finished_at__lte=moment)
        rows = (
            rows.filter(created_at__lte=moment)
            .annotate(finished_at=Coalesce("actual_end", "updated_at"))
            .exclude(finished)
        )
    else:
        rows = rows.exclude(base_state__in=FINISHED)
    corrective = Q(wo_type__system_category="CORRECTIVE")
    counts = {
        row["key"]: row
        for row in rows.values("key").annotate(
            correctives=Count("id", filter=corrective),
            overdue=Count("id", filter=~corrective & Q(due_date__lt=moment)),
        )
    }
    result = {}
    for key in keys:
        row = counts.get(key, {"correctives": 0, "overdue": 0})
        score = (
            100 - OPEN_CORRECTIVE_PENALTY * row["correctives"] - OVERDUE_PENALTY * row["overdue"]
        )
        result[key] = {
            "present": True,
            "open_correctives": row["correctives"],
            "overdue_others": row["overdue"],
            "score": max(0, score),
        }
    return result


def _age_pct(machine: Asset, day: date) -> int | None:
    start = machine.commissioning_date or (
        date(machine.manufacture_year, 1, 1) if machine.manufacture_year else None
    )
    if start is None:
        return None
    years = max((day - start).days, 0) / 365.25
    return round(min(years / DESIGN_LIFE_YEARS, 1) * 100)


def _wear(machines: dict, site_ids, day: date) -> dict:
    components = defaultdict(list)
    rows = (
        Asset.objects.filter(site_id__in=site_ids, expected_life_value__gt=0)
        .exclude(node_type=NodeType.MACHINE)
        .annotate(key=Substr("path", 1, KEY))
        .filter(key__in=list(machines))
        .values("key", "code", "name", "usage_since_install", "expected_life_value")
    )
    for row in rows:
        ratio = min(float(row["usage_since_install"] or 0) / float(row["expected_life_value"]), 1)
        components[row["key"]].append((ratio, row["code"], row["name"]))
    result = {}
    for key, machine in machines.items():
        age = _age_pct(machine, day)
        parts = components.get(key, [])
        comp = round(sum(ratio for ratio, _c, _n in parts) / len(parts) * 100) if parts else None
        shares = [value for value in (age, comp) if value is not None]
        if not shares:
            result[key] = {"present": False, "score": None, "age_pct": None, "components_pct": None}
            continue
        worn = max(parts) if parts else None
        result[key] = {
            "present": True,
            "score": round(100 - sum(shares) / len(shares)),
            "age_pct": age,
            "components_pct": comp,
            "tracked_components": len(parts),
            "most_worn": (
                {"code": worn[1], "name": worn[2], "pct": round(worn[0] * 100)} if worn else None
            ),
        }
    return result


def _caps(machine: Asset, measured: dict, *, live: bool) -> list[tuple[str, int]]:
    """Plafonds : un point en alarme ou une machine en panne → au plus 39 (« À traiter ») ; un
    point en alerte → au plus 69 (« À surveiller »), quelles que soient les autres composantes.
    À une date passée, le statut de la machine n'est pas connu : seul l'état des mesures vaut."""
    caps = []
    if measured["alarm"]:
        caps.append(("ALARM", ALARM_CAP))
    elif measured["warning"]:
        caps.append(("WARNING", WARNING_CAP))
    if live and machine.status == "BROKEN_DOWN":
        caps.append(("BROKEN_DOWN", ALARM_CAP))
    return caps


def compute_many(machines, *, as_of: datetime | None = None) -> dict:
    """Santé de chaque machine (clé : identifiant) ; `as_of` : à cette date."""
    machines = [machine for machine in machines]
    if not machines:
        return {}
    moment = as_of or timezone.now()
    by_key = {_key(machine.path): machine for machine in machines}
    keys = list(by_key)
    site_ids = {machine.site_id for machine in machines}
    day = timezone.localtime(moment).date()
    parts = {
        "measurements": _measurements(keys, site_ids, moment, as_of is not None),
        "failures": _failures(keys, site_ids, moment),
        "backlog": _backlog(keys, site_ids, moment, as_of is not None),
        "wear": _wear(by_key, site_ids, day),
    }
    result = {}
    for key, machine in by_key.items():
        components = {name: values[key] for name, values in parts.items()}
        weights = {name: weight for name, weight in WEIGHTS.items() if components[name]["present"]}
        total = sum(weights.values())
        score = round(
            sum(components[name]["score"] * weight for name, weight in weights.items()) / total
        )
        caps = _caps(machine, components["measurements"], live=as_of is None)
        components["caps"] = [reason for reason, _limit in caps]
        score = min([score, *(limit for _reason, limit in caps)])
        result[machine.pk] = Health(
            score=score, band=band(score), components=components, weights=weights
        )
    return result


def compute(machine, *, as_of: datetime | None = None) -> Health:
    return compute_many([machine], as_of=as_of)[machine.pk]


def snapshot(machines, *, day: date | None = None) -> int:
    """Instantané du jour (unique par machine et jour) ; renvoie le nombre de machines."""
    from apps.monitoring.models import AssetHealthSnapshot

    machines = list(machines)
    day = day or timezone.localdate()
    for machine_id, health in compute_many(machines).items():
        AssetHealthSnapshot.objects.update_or_create(
            asset_id=machine_id,
            day=day,
            defaults={
                "score": health.score,
                "components": {**health.components, "weights": health.weights},
                "method_version": METHOD_VERSION,
            },
        )
    return len(machines)


def readable_machines(user, perm: str = "monitoring.view_measurementpoint", site=None):
    """Machines (non réformées) des sites où `user` lit la surveillance."""
    from apps.core.rbac import site_access

    access = site_access(user, perm)
    rows = Asset.objects.filter(node_type=NodeType.MACHINE).exclude(status="DECOMMISSIONED")
    if user.organisation_id is not None:
        rows = rows.filter(site__organisation_id=user.organisation_id)
    if not access.all_sites:
        rows = rows.filter(site_id__in=access.site_ids)
    if site is not None:
        rows = rows.filter(site_id=site)
    return rows.select_related("site")
