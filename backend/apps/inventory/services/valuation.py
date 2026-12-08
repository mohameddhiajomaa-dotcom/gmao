"""Valeur du stock au CUMP (SPEC 10.6) : par famille, par magasin, par machine (Q15 : articles
de sa nomenclature, exclusifs et partagés séparés)."""

from collections import defaultdict
from decimal import Decimal
from uuid import UUID

from apps.inventory.models import ItemStock

MONEY = Decimal("0.001")
ROOT_LENGTH = 32  # premier segment du chemin d'un actif : sa machine


def _money(value) -> str:
    return Decimal(value).quantize(MONEY)


def _lines(site_ids):
    return ItemStock.objects.filter(
        warehouse__site_id__in=site_ids, qty_on_hand__gt=0
    ).select_related("item__category", "warehouse")


def valuation(site_ids, by: str) -> list[dict]:
    """Lignes `{id, code, name, value}` (plus `exclusive_value` et `shared_value` par machine),
    triées par valeur décroissante."""
    if by == "machine":
        return _by_machine(site_ids)
    totals: dict = defaultdict(Decimal)
    labels: dict = {}
    for line in _lines(site_ids):
        node = line.warehouse if by == "warehouse" else line.item.category
        totals[node.pk] += line.qty_on_hand * line.average_cost
        labels[node.pk] = node
    rows = [
        {"id": key, "code": labels[key].code, "name": labels[key].name, "value": _money(value)}
        for key, value in totals.items()
    ]
    return sorted(rows, key=lambda row: (-row["value"], row["code"]))


def _by_machine(site_ids) -> list[dict]:
    from apps.assets.models import Asset, BomLine

    value_by_item: dict = defaultdict(Decimal)
    for line in _lines(site_ids):
        value_by_item[line.item_id] += line.qty_on_hand * line.average_cost
    machines_by_item: dict = defaultdict(set)
    for item_id, path in BomLine.objects.filter(
        asset__site_id__in=site_ids, item_id__in=list(value_by_item)
    ).values_list("item_id", "asset__path"):
        machines_by_item[item_id].add(path[:ROOT_LENGTH])
    exclusive: dict = defaultdict(Decimal)
    shared: dict = defaultdict(Decimal)
    for item_id, machines in machines_by_item.items():
        for key in machines:
            if len(machines) == 1:
                exclusive[key] += value_by_item[item_id]
            else:
                shared[key] += value_by_item[item_id]
    keys = set(exclusive) | set(shared)
    machines = {
        asset.pk.hex: asset
        for asset in Asset.all_objects.filter(pk__in=[UUID(key) for key in keys])
    }
    rows = [
        {
            "id": machines[key].pk,
            "code": machines[key].code,
            "name": machines[key].name,
            "value": _money(exclusive[key] + shared[key]),
            "exclusive_value": _money(exclusive[key]),
            "shared_value": _money(shared[key]),
        }
        for key in keys
        if key in machines
    ]
    return sorted(rows, key=lambda row: (-row["value"], row["code"]))
