"""Emplacements : création, modification, déplacement et suppression, ordre des niveaux."""

from collections.abc import Callable

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.common.tree import rebase
from apps.locations.models import RANKS, Location, LocationType

UsageCheck = Callable[[Location], str | None]

# Contrôles enregistrés par les apps qui utilisent les emplacements (ex. machines installées).
_usage_checks: list[UsageCheck] = []

EDITABLE_FIELDS = {"code", "name", "location_type", "floor_number", "description", "is_active"}


def register_usage_check(check: UsageCheck) -> None:
    _usage_checks.append(check)


def _label(location_type: str) -> str:
    return str(LocationType(location_type).label)


def _order_message(location_type: str, blocking_type: str) -> str:
    return _(
        "« %(type)s » ne peut pas être placé sous « %(parent)s » "
        "(ordre : bâtiment, niveau, zone ou atelier, ligne, poste)."
    ) % {"type": _label(location_type), "parent": _label(blocking_type)}


def _nearest_ranked(node: Location | None) -> tuple[int, str | None]:
    """Rang et type du plus proche ancêtre (ou soi) rangé ; 0 directement sous le site."""
    while node is not None:
        if node.location_type in RANKS:
            return RANKS[node.location_type], node.location_type
        node = node.parent
    return 0, None


def _order_error(location: Location, parent: Location | None) -> str | None:
    """Vérifie l'ordre pour le nœud et, s'il existe déjà, pour tout son sous-arbre."""

    def placed(node_type: str, inherited: tuple[int, str | None]):
        rank = RANKS.get(node_type)
        if rank is not None and rank <= inherited[0]:
            return None, _order_message(node_type, inherited[1])
        return ((rank, node_type) if rank is not None else inherited), None

    state, error = placed(location.location_type, _nearest_ranked(parent))
    if error or not location.path:
        return error
    inherited = {location.pk: state}
    for node in sorted(location.descendants(), key=lambda row: row.path.count("/")):
        node_state, error = placed(node.location_type, inherited[node.parent_id])
        if error:
            return error
        inherited[node.pk] = node_state
    return None


def _validate(location: Location, *, parent: Location | None, order_field: str) -> None:
    errors: dict[str, list[str]] = {}
    if parent is not None and parent.site_id != location.site_id:
        errors["parent"] = [_("Le parent doit être sur le même site.")]
    elif (
        parent is not None
        and location.path
        and (parent.pk == location.pk or parent.path.startswith(location.path))
    ):
        errors["parent"] = [
            _(
                "Un emplacement ne peut pas être placé sous lui-même "
                "ou sous l'un de ses descendants."
            )
        ]
    else:
        message = _order_error(location, parent)
        if message:
            errors[order_field] = [message]
    if location.floor_number is not None and location.location_type != LocationType.FLOOR:
        errors["floor_number"] = [_("Seul un niveau porte un numéro d'étage.")]
    duplicate = Location.objects.filter(site_id=location.site_id, code__iexact=location.code)
    if not location._state.adding:
        duplicate = duplicate.exclude(pk=location.pk)
    if duplicate.exists():
        errors["code"] = [_("Ce code existe déjà sur ce site.")]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def create_location(
    *,
    site,
    code: str,
    name: str,
    location_type: str,
    parent: Location | None = None,
    floor_number: int | None = None,
    description: str = "",
    is_active: bool = True,
    user=None,
) -> Location:
    location = Location(
        site=site,
        parent=parent,
        code=code.strip(),
        name=name.strip(),
        location_type=location_type,
        floor_number=floor_number,
        description=description,
        is_active=is_active,
        created_by=user,
        updated_by=user,
    )
    _validate(location, parent=parent, order_field="parent")
    location.save()
    return location


@transaction.atomic
def update_location(location: Location, *, user=None, **changes) -> Location:
    unknown = set(changes) - EDITABLE_FIELDS
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    for field, value in changes.items():
        setattr(location, field, value.strip() if field in {"code", "name"} else value)
    _validate(location, parent=location.parent, order_field="location_type")
    location.updated_by = user
    location.save()
    return location


@transaction.atomic
def move_location(location: Location, parent: Location | None, *, user=None) -> Location:
    Location.objects.select_for_update().filter(pk=location.pk).first()
    location.refresh_from_db(fields=["path", "parent", "location_type", "site"])
    _validate(location, parent=parent, order_field="parent")
    rebase(location, parent)
    location.updated_by = user
    location.save()
    return location


@transaction.atomic
def delete_location(location: Location, *, user=None) -> None:
    if location.children.filter(deleted_at__isnull=True).exists():
        raise BusinessRuleError(
            _("Supprimez ou déplacez d'abord les sous-emplacements."), code="has_children"
        )
    for check in _usage_checks:
        message = check(location)
        if message:
            raise BusinessRuleError(message, code="in_use")
    location.delete(user=user)
