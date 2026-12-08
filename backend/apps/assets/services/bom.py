"""Nomenclatures (SPEC 10.2) : pièces installées sur une machine ou un composant, « où utilisé »,
et règle 12 (réforme d'une machine)."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.assets.models import (
    Asset,
    AssetStatus,
    BomLine,
    BomSource,
    NodeType,
    TemplateBomLine,
    TemplateNode,
)
from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import Item

LINE_FIELDS = {"item", "installed_quantity", "position_ref", "notes"}


def ensure_editable(asset: Asset) -> None:
    if asset.status == AssetStatus.DECOMMISSIONED:
        raise BusinessRuleError(
            _("La nomenclature d'une machine réformée ne change plus."), code="decommissioned"
        )


def _check(line: BomLine) -> None:
    errors: dict[str, list[str]] = {}
    line.position_ref = (line.position_ref or "").strip()
    if line.installed_quantity is None or line.installed_quantity <= 0:
        errors["installed_quantity"] = [_("La quantité installée doit être positive.")]
    item = line.item
    if item.organisation_id != line.asset.site.organisation_id or item.deleted_at is not None:
        errors["item"] = [_("Choisissez un article du catalogue.")]
    else:
        duplicate = BomLine.objects.filter(
            asset_id=line.asset_id, item_id=item.pk, position_ref__iexact=line.position_ref
        )
        if not line._state.adding:
            duplicate = duplicate.exclude(pk=line.pk)
        if duplicate.exists():
            errors["item"] = [_("Cet article figure déjà à ce repère.")]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def add_line(
    asset: Asset,
    *,
    item,
    installed_quantity,
    position_ref: str = "",
    source: str = BomSource.MANUAL,
    notes: str = "",
    user=None,
) -> BomLine:
    ensure_editable(asset)
    line = BomLine(
        asset=asset,
        item=item,
        installed_quantity=installed_quantity,
        position_ref=position_ref,
        source=source,
        notes=notes,
        created_by=user,
        updated_by=user,
    )
    _check(line)
    line.save()
    return line


@transaction.atomic
def update_line(line: BomLine, *, user=None, **changes) -> BomLine:
    ensure_editable(line.asset)
    for field, value in changes.items():
        if field not in LINE_FIELDS:
            raise ValueError(f"Champ non modifiable : {field}")
        setattr(line, field, value)
    _check(line)
    line.updated_by = user
    line.save()
    return line


@transaction.atomic
def delete_line(line: BomLine, *, user=None) -> None:
    ensure_editable(line.asset)
    line.delete()


def _item_fields(item) -> dict:
    return {
        "item": item.pk,
        "item_code": item.code,
        "item_name": item.name,
        "criticality": item.criticality,
        "stock_unit_code": item.stock_unit.code,
    }


def spare_parts(asset: Asset) -> list[dict]:
    """Pièces de l'arbre : lignes du nœud et de ses descendants, puis pièces de remplacement
    de ses composants."""
    nodes = asset.descendants(include_self=True)
    lines = BomLine.objects.filter(asset__in=nodes).select_related(
        "asset", "item", "item__stock_unit"
    )
    rows = [
        {
            "kind": "BOM",
            "id": line.pk,
            "asset": line.asset_id,
            "asset_code": line.asset.code,
            "asset_name": line.asset.name,
            **_item_fields(line.item),
            "installed_quantity": line.installed_quantity,
            "position_ref": line.position_ref,
            "source": line.source,
        }
        for line in sorted(lines, key=lambda row: (row.asset.code, row.item.code, row.position_ref))
    ]
    spares = nodes.filter(node_type=NodeType.COMPONENT, spare_item__isnull=False).select_related(
        "spare_item", "spare_item__stock_unit"
    )
    rows += [
        {
            "kind": "SPARE",
            "id": None,
            "asset": node.pk,
            "asset_code": node.code,
            "asset_name": node.name,
            **_item_fields(node.spare_item),
            "installed_quantity": Decimal("1"),
            "position_ref": "",
            "source": "",
        }
        for node in sorted(spares, key=lambda row: row.code)
    ]
    return rows


def where_used(item, *, sites) -> list[dict]:
    """Nœuds non supprimés qui utilisent l'article (ligne ou pièce de remplacement), sur les
    `sites` donnés (`None` : tous)."""
    lines = BomLine.objects.filter(item=item, asset__deleted_at__isnull=True).select_related(
        "asset", "asset__site"
    )
    spares = Asset.objects.filter(spare_item=item).select_related("site")
    if sites is not None:
        lines = lines.filter(asset__site_id__in=sites)
        spares = spares.filter(site_id__in=sites)
    used = [("BOM", line.asset, line.installed_quantity, line.position_ref) for line in lines]
    used += [("SPARE", node, Decimal("1"), "") for node in spares]
    root_ids = {node.ancestor_ids[0] for _kind, node, _qty, _ref in used if node.ancestor_ids}
    roots = {row.pk: row for row in Asset.all_objects.filter(pk__in=root_ids)}
    rows = []
    for kind, node, quantity, position in used:
        machine = roots.get(node.ancestor_ids[0]) if node.ancestor_ids else node
        rows.append(
            {
                "kind": kind,
                "asset": node.pk,
                "asset_code": node.code,
                "asset_name": node.name,
                "node_type": node.node_type,
                "status": node.status,
                "site_code": node.site.code,
                "machine": machine.pk,
                "machine_code": machine.code,
                "installed_quantity": quantity,
                "position_ref": position,
            }
        )
    return sorted(rows, key=lambda row: (row["site_code"], row["machine_code"], row["asset_code"]))


def item_usage(item) -> str | None:
    """Refus de suppression d'un article utilisé (nœuds réformés compris)."""
    nodes = set(
        BomLine.objects.filter(item=item, asset__deleted_at__isnull=True).values_list(
            "asset_id", flat=True
        )
    )
    nodes |= set(Asset.objects.filter(spare_item=item).values_list("id", flat=True))
    alive = {"template__deleted_at__isnull": True}
    models = set(
        TemplateBomLine.objects.filter(item=item, **alive).values_list("template_id", flat=True)
    )
    models |= set(
        TemplateNode.objects.filter(spare_item=item, **alive).values_list("template_id", flat=True)
    )
    counts = {"count": len(nodes), "templates": len(models)}
    if nodes and models:
        return (
            _("Utilisé sur %(count)s machine(s) ou composant(s) et %(templates)s modèle(s).")
            % counts
        )
    if nodes:
        return _("Utilisé sur %(count)s machine(s) ou composant(s).") % counts
    if models:
        return _("Utilisé dans %(templates)s modèle(s) de machine.") % counts
    return None


def flag_orphan_items(node: Asset, *, user=None) -> int:
    """Règle 12 : après la réforme de `node` (et de son arbre), marque « à revoir » les articles
    de ses lignes et pièces de remplacement qui ne servent plus sur aucun nœud actif."""
    from apps.inventory.services import items as item_services

    node_ids = list(node.descendants(include_self=True).values_list("id", flat=True))
    candidates = set(
        BomLine.objects.filter(asset_id__in=node_ids).values_list("item_id", flat=True)
    )
    candidates |= set(
        Asset.objects.filter(id__in=node_ids, spare_item__isnull=False).values_list(
            "spare_item_id", flat=True
        )
    )
    if not candidates:
        return 0
    active = Asset.objects.exclude(status=AssetStatus.DECOMMISSIONED)
    still_used = set(
        BomLine.objects.filter(item_id__in=candidates, asset__in=active).values_list(
            "item_id", flat=True
        )
    )
    still_used |= set(
        active.filter(spare_item_id__in=candidates).values_list("spare_item_id", flat=True)
    )
    reason = _("%(code)s réformé le %(date)s : seul équipement à utiliser cet article.") % {
        "code": node.code,
        "date": timezone.localdate().strftime("%d/%m/%Y"),
    }
    orphans = Item.objects.filter(pk__in=candidates - still_used).order_by("code")
    return item_services.flag_for_review(orphans, reason=reason, user=user)
