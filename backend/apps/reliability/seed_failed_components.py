"""Lot 22.2 (E77) : composant défaillant des pannes de l'historique du jeu de démonstration.

Le MTBF par type de composant compte les pannes dont le composant défaillant est renseigné ; le
jeu des phases précédentes ne le renseignait pas. Pour chaque panne sans composant défaillant :
le composant lui-même si l'OT porte sur un composant ; sinon, sur la machine, le composant dont le
type correspond au mode de la panne (table ci-dessous), à défaut un composant de la machine choisi
de façon stable. Rejouable : seules les pannes sans composant défaillant sont traitées."""

import hashlib

from apps.assets.models import Asset, AssetStatus, NodeType
from apps.core.models import Organisation
from apps.work.models import BaseState, WorkOrder

# Mode de défaillance (code Problème) → types de composant, du plus probable au moins probable.
PREFERRED = {
    "ELE-MOT": ("MOT",),
    "ELE-DIS": ("VAR", "MOT"),
    "ELE-ALI": ("VAR", "API"),
    "MEC-VIB": ("ROU", "MOT", "RED"),
    "MEC-BLQ": ("RED", "ROU", "VER"),
    "MEC-FUI": ("RED", "VER", "POM"),
    "AUT-API": ("API",),
    "AUT-CAP": ("CAP", "API"),
    "AUT-COM": ("API", "VAR"),
    "HYD-FUI": ("VER", "POM", "HYD"),
    "HYD-PRE": ("POM", "HYD", "VER"),
    "HYD-VER": ("VER",),
    "UTI-REF": ("MOT", "VAR"),
}


def _stable_pick(components: list, key: str):
    digest = int(hashlib.md5(key.encode(), usedforsecurity=False).hexdigest(), 16)
    return components[digest % len(components)]


def seed_failed_components(org: Organisation) -> str:
    orders = (
        WorkOrder.objects.filter(
            organisation=org,
            wo_type__system_category="CORRECTIVE",
            base_state=BaseState.CLOSED,
            failure_class__isnull=False,
            asset__isnull=False,
            failed_component__isnull=True,
        )
        .select_related("asset", "failure_problem")
        .order_by("code")
    )
    by_machine: dict = {}
    filled = 0
    for order in orders:
        asset = order.asset
        if asset.node_type == NodeType.COMPONENT:
            chosen = asset
        else:
            if asset.pk not in by_machine:
                by_machine[asset.pk] = list(
                    Asset.objects.filter(path__startswith=asset.path, node_type=NodeType.COMPONENT)
                    .exclude(status=AssetStatus.DECOMMISSIONED)
                    .select_related("asset_class")
                    .order_by("code")
                )
            components = by_machine[asset.pk]
            if not components:
                continue
            code = order.failure_problem.code if order.failure_problem_id else ""
            chosen = None
            for kind in PREFERRED.get(code, ()):
                matches = [c for c in components if c.asset_class and c.asset_class.code == kind]
                if matches:
                    chosen = _stable_pick(matches, order.code)
                    break
            if chosen is None:
                chosen = _stable_pick(components, order.code)
        WorkOrder.objects.filter(pk=order.pk).update(failed_component=chosen)
        filled += 1
    return f"composants défaillants : {filled} pannes renseignées"
