"""Périmètre d'un indicateur (E34) : sites lisibles, machine ou emplacement, période.

Les machines sont les racines de l'arbre des actifs : la racine d'un actif est le premier segment
de son chemin (32 caractères hexadécimaux), ce qui permet de rattacher un OT posé sur un composant
à sa machine sans parcourir l'arbre."""

from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Q, QuerySet
from django.db.models.functions import Coalesce, Substr
from django.utils import timezone

from apps.assets.models import Asset, AssetStatus, NodeType
from apps.locations.models import Location
from apps.work.models import BaseState, WorkOrder, WorkRequest
from apps.work.selectors import machine_of

ROOT_LENGTH = 32


def root_key(path: str) -> str:
    """Clé de la machine (racine) d'un actif, à partir de son chemin."""
    return path[:ROOT_LENGTH]


@dataclass(frozen=True)
class Scope:
    site_ids: tuple
    start: datetime
    end: datetime
    asset: Asset | None = None
    location: Location | None = None
    include_components: bool = True
    tz: ZoneInfo = field(default_factory=lambda: ZoneInfo(settings.TIME_ZONE))
    # Machines (clés de racine) retenues par le filtre d'une carte de l'accueil (E43).
    machine_keys: frozenset | None = None

    def __post_init__(self):
        # Une période qui déborde dans le futur s'arrête à maintenant.
        object.__setattr__(self, "end", min(self.end, timezone.now()))

    @property
    def hours(self) -> float:
        return max((self.end - self.start).total_seconds(), 0) / 3600


def _machine_keys_under(location: Location) -> QuerySet:
    rows = Asset.objects.filter(
        node_type=NodeType.MACHINE, location__path__startswith=location.path
    )
    return rows.annotate(key=Substr("path", 1, ROOT_LENGTH)).values_list("key", flat=True)


def _target(rows: QuerySet, scope: Scope, location_field: str) -> QuerySet:
    """Restreint des OT ou des DI aux machines du filtre, puis à la machine (ou au composant)
    ou à l'emplacement."""
    if scope.machine_keys is not None:
        rows = rows.annotate(filter_key=Substr("asset__path", 1, ROOT_LENGTH)).filter(
            filter_key__in=scope.machine_keys
        )
    if scope.asset is not None:
        if scope.include_components:
            return rows.filter(asset__path__startswith=scope.asset.path)
        return rows.filter(asset=scope.asset)
    if scope.location is not None:
        rows = rows.annotate(machine_key=Substr("asset__path", 1, ROOT_LENGTH))
        return rows.filter(
            Q(machine_key__in=_machine_keys_under(scope.location))
            | Q(**{f"{location_field}__path__startswith": scope.location.path})
        )
    return rows


def work_orders(scope: Scope) -> QuerySet:
    """OT du périmètre, toutes périodes (chaque calcul applique sa date)."""
    return _target(WorkOrder.objects.filter(site_id__in=scope.site_ids), scope, "location")


def work_requests(scope: Scope) -> QuerySet:
    return _target(WorkRequest.objects.filter(site_id__in=scope.site_ids), scope, "location")


def machines(scope: Scope) -> QuerySet:
    """Machines en service ou arrêtées (pas réformées) du périmètre."""
    rows = Asset.objects.filter(site_id__in=scope.site_ids, node_type=NodeType.MACHINE).exclude(
        status=AssetStatus.DECOMMISSIONED
    )
    if scope.machine_keys is not None:
        rows = rows.annotate(filter_key=Substr("path", 1, ROOT_LENGTH)).filter(
            filter_key__in=scope.machine_keys
        )
    if scope.asset is not None:
        machine = machine_of(scope.asset)
        return rows.filter(pk=machine.pk) if machine is not None else rows.none()
    if scope.location is not None:
        return rows.filter(location__path__startswith=scope.location.path)
    return rows


def failures(scope: Scope) -> QuerySet:
    """Défaillances (conception § 18) : correctifs clôturés avec codes, datés par le début de
    leur arrêt, à défaut leur début réel, à défaut leur création."""
    return (
        work_orders(scope)
        .filter(
            wo_type__system_category="CORRECTIVE",
            base_state=BaseState.CLOSED,
            failure_class__isnull=False,
            asset__isnull=False,
        )
        .exclude(asset__status=AssetStatus.DECOMMISSIONED)
        .annotate(occurred_at=Coalesce("downtime_start", "actual_start", "created_at"))
        .filter(occurred_at__gte=scope.start, occurred_at__lt=scope.end)
    )


def labor_visible(user, scope: "Scope") -> bool:
    """Main-d'œuvre des indicateurs (E56) : permission sur chaque site de la portée (le site de
    la machine ou de l'emplacement filtré, sinon tous les sites retenus)."""
    from apps.work.services.cost_visibility import can_see_labor

    if scope.asset is not None:
        site_ids = [scope.asset.site_id]
    elif scope.location is not None:
        site_ids = [scope.location.site_id]
    else:
        site_ids = list(scope.site_ids)
    return can_see_labor(user, site_ids)
