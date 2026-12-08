"""Positions des machines sur le plan d'usine, historisées (règle 6, lot 19.1, E72).

Chaque placement ferme la position actuelle et en ouvre une nouvelle. Une machine ne se place que
sur le plan de son bâtiment ou de son niveau ; si elle change d'emplacement hors de celui-ci, sa
position est fermée."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.assets.models import Asset, AssetPosition, AssetStatus, NodeType
from apps.common.exceptions import BusinessRuleError
from apps.locations import floor_plans
from apps.locations.models import FloorPlan

LEFT_LOCATION = "Changement d'emplacement"


def current_position(asset: Asset) -> AssetPosition | None:
    return (
        AssetPosition.objects.filter(asset=asset, valid_to__isnull=True)
        .select_related("floor_plan", "floor_plan__location")
        .first()
    )


def _under_plan(location, plan: FloorPlan) -> bool:
    return location is not None and (
        location.pk == plan.location_id or plan.location_id in location.ancestor_ids
    )


def _check(asset: Asset, plan: FloorPlan) -> None:
    if asset.node_type != NodeType.MACHINE:
        raise ValidationError({"asset": [_("Seule une machine se place sur le plan.")]})
    if asset.status == AssetStatus.DECOMMISSIONED:
        raise BusinessRuleError(_("Une machine réformée ne se place plus."), code="decommissioned")
    if plan.site_id != asset.site_id:
        raise ValidationError({"floor_plan": [_("Le plan doit être sur le site de la machine.")]})
    if not _under_plan(asset.location, plan):
        raise ValidationError(
            {
                "floor_plan": [
                    _(
                        "La machine n'est pas installée dans ce bâtiment ou ce niveau : "
                        "déplacez-la d'abord dans l'arbre des emplacements."
                    )
                ]
            }
        )


def _same(position: AssetPosition, plan, values: dict) -> bool:
    return position.floor_plan_id == plan.pk and all(
        getattr(position, key) == value for key, value in values.items()
    )


def _decimal(value, places: str) -> Decimal | None:
    return None if value in (None, "") else Decimal(str(value)).quantize(Decimal(places))


@transaction.atomic
def place(
    asset: Asset,
    plan: FloorPlan,
    *,
    x_m,
    y_m,
    rotation_deg=0,
    width_m=None,
    depth_m=None,
    reason: str = "",
    user=None,
) -> AssetPosition:
    asset = (
        Asset.objects.select_for_update(of=("self",)).select_related("location").get(pk=asset.pk)
    )
    _check(asset, plan)
    floor_plans.check_inside(plan, x_m, y_m)
    rotation = int(rotation_deg or 0)
    if not 0 <= rotation <= 359:
        raise ValidationError({"rotation_deg": [_("Rotation de 0 à 359°.")]})
    values = {
        "x_m": _decimal(x_m, "0.001"),
        "y_m": _decimal(y_m, "0.001"),
        "rotation_deg": rotation,
        "width_m": _decimal(width_m, "0.01"),
        "depth_m": _decimal(depth_m, "0.01"),
    }
    for field in ("width_m", "depth_m"):
        if values[field] is not None and values[field] <= 0:
            raise ValidationError({field: [_("L'emprise doit être positive.")]})
    current = AssetPosition.objects.select_for_update().filter(asset=asset, valid_to__isnull=True)
    current = current.first()
    if current is not None:
        if _same(current, plan, values):
            raise BusinessRuleError(
                _("La machine est déjà à cette position."), code="same_position"
            )
        current.valid_to = timezone.now()
        current.save(update_fields=["valid_to", "updated_at"])
    return AssetPosition.objects.create(
        asset=asset,
        floor_plan=plan,
        moved_by=user,
        reason=(reason or "").strip(),
        created_by=user,
        updated_by=user,
        **values,
    )


@transaction.atomic
def remove(asset: Asset, *, reason: str = "", user=None) -> AssetPosition:
    """« Retirer du plan » : ferme la position actuelle."""
    current = (
        AssetPosition.objects.select_for_update().filter(asset=asset, valid_to__isnull=True).first()
    )
    if current is None:
        raise BusinessRuleError(_("La machine n'est pas placée sur un plan."), code="not_placed")
    current.valid_to = timezone.now()
    if reason.strip():
        current.reason = f"{current.reason}\n{reason.strip()}".strip()
    current.updated_by = user
    current.save()
    return current


def close_if_left(asset: Asset, *, user=None) -> None:
    """Après un changement d'emplacement : ferme la position si la machine a quitté le bâtiment
    ou le niveau de son plan (appelé par `movements.move_asset`)."""
    current = current_position(asset)
    if current is None or _under_plan(asset.location, current.floor_plan):
        return
    current.valid_to = timezone.now()
    current.updated_by = user
    current.save(update_fields=["valid_to", "updated_by", "updated_at"])


@transaction.atomic
def place_warehouse(warehouse, plan: FloorPlan | None, *, x_m=None, y_m=None, user=None):
    """Position d'un magasin sur un plan ; `plan=None` retire le magasin du plan."""
    if plan is None:
        warehouse.floor_plan, warehouse.x_m, warehouse.y_m = None, None, None
    else:
        if plan.site_id != warehouse.site_id:
            raise ValidationError({"floor_plan": [_("Le plan doit être sur le site du magasin.")]})
        floor_plans.check_inside(plan, x_m, y_m)
        warehouse.floor_plan = plan
        warehouse.x_m, warehouse.y_m = _decimal(x_m, "0.001"), _decimal(y_m, "0.001")
    warehouse.updated_by = user
    warehouse.save()
    return warehouse


def close_plan(plan: FloorPlan, *, user=None) -> None:
    """Plan supprimé : les positions ouvertes sont fermées, les magasins retirés du plan."""
    from apps.inventory.models import Warehouse

    AssetPosition.objects.filter(floor_plan=plan, valid_to__isnull=True).update(
        valid_to=timezone.now(), updated_by=user
    )
    Warehouse.objects.filter(floor_plan=plan).update(floor_plan=None, x_m=None, y_m=None)
