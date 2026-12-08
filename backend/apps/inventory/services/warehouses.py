"""Magasins et emplacements de rangement (SPEC 10.3, lot 8)."""

import string

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import Bin, Warehouse

MAX_GRID = 99


def _stamp(row, user) -> None:
    if user is None:
        return
    if row._state.adding:
        row.created_by = user
    row.updated_by = user


def _clean(value: str) -> str:
    return (value or "").strip().upper()


def default_warehouse(site) -> Warehouse | None:
    """Magasin principal actif du site (source des pièces des OT par défaut)."""
    return Warehouse.objects.filter(site=site, is_default=True, is_active=True).first()


@transaction.atomic
def save_warehouse(warehouse: Warehouse, *, user) -> Warehouse:
    warehouse.code = _clean(warehouse.code)
    warehouse.name = (warehouse.name or "").strip()
    errors: dict[str, list[str]] = {}
    if not warehouse.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    elif (
        Warehouse.objects.filter(
            site__organisation_id=warehouse.site.organisation_id, code__iexact=warehouse.code
        )
        .exclude(pk=warehouse.pk)
        .exists()
    ):
        errors["code"] = [_("Ce code existe déjà.")]
    if not warehouse.name:
        errors["name"] = [_("Ce champ est obligatoire.")]
    manager = warehouse.manager
    if manager is not None and manager.organisation_id != warehouse.site.organisation_id:
        errors["manager"] = [_("Personne inconnue.")]
    if errors:
        raise ValidationError(errors)
    _stamp(warehouse, user)
    warehouse.save()
    if warehouse.is_default:
        Warehouse.objects.filter(site=warehouse.site, is_default=True).exclude(
            pk=warehouse.pk
        ).update(is_default=False)
    return warehouse


def has_stock(warehouse: Warehouse) -> bool:
    """Le magasin a-t-il du stock ou un historique de mouvements ?"""
    lines = getattr(warehouse, "stock_lines", None)
    return lines is not None and lines.exists()


@transaction.atomic
def delete_warehouse(warehouse: Warehouse, *, user) -> None:
    if has_stock(warehouse):
        raise BusinessRuleError(
            _("Ce magasin a du stock ou des mouvements : désactivez-le."), code="has_stock"
        )
    warehouse.delete(user=user)


def bin_code(aisle: str, rack: str, level: str, slot: str) -> str:
    return "-".join(part for part in (aisle, rack, level, slot) if part)


@transaction.atomic
def save_bin(row: Bin, *, user) -> Bin:
    for field in ("aisle", "rack", "level", "slot"):
        setattr(row, field, _clean(getattr(row, field)))
    row.code = bin_code(row.aisle, row.rack, row.level, row.slot)
    errors: dict[str, list[str]] = {}
    if not row.aisle:
        errors["aisle"] = [_("Ce champ est obligatoire.")]
    elif Bin.objects.filter(warehouse=row.warehouse, code=row.code).exclude(pk=row.pk).exists():
        errors["code"] = [_("Cet emplacement existe déjà.")]
    if errors:
        raise ValidationError(errors)
    _stamp(row, user)
    row.save()
    return row


def _aisles(spec: str) -> list[str]:
    """« A-C » → A, B, C ; « A » → A ; « A,C » → A, C."""
    text = _clean(spec).replace(" ", "")
    error = ValidationError({"aisles": [_("Plage d'allées invalide (ex. A-C).")]})
    letters: list[str] = []
    for part in filter(None, text.split(",")):
        if "-" in part:
            start, _sep, end = part.partition("-")
            if (
                len(start) != 1
                or len(end) != 1
                or start not in string.ascii_uppercase
                or end not in string.ascii_uppercase
                or end < start
            ):
                raise error
            letters += [chr(code) for code in range(ord(start), ord(end) + 1)]
        elif part.isalnum():
            letters.append(part)
        else:
            raise error
    if not letters:
        raise error
    return list(dict.fromkeys(letters))


@transaction.atomic
def generate_bins(
    warehouse: Warehouse, *, aisles: str, racks: int, levels: int, slots: int, user
) -> int:
    """Crée la grille allée × étagère × niveau (× case) ; les emplacements existants sont gardés.
    Renvoie le nombre d'emplacements créés."""
    letters = _aisles(aisles)
    errors: dict[str, list[str]] = {}
    for field, value, minimum in (("racks", racks, 1), ("levels", levels, 1), ("slots", slots, 0)):
        if not minimum <= value <= MAX_GRID:
            errors[field] = [
                _("Nombre entre %(min)s et %(max)s.") % {"min": minimum, "max": MAX_GRID}
            ]
    if errors:
        raise ValidationError(errors)
    existing = set(warehouse.bins.values_list("code", flat=True))
    rows = []
    for aisle in letters:
        for rack in range(1, racks + 1):
            for level in range(1, levels + 1):
                for slot in range(1, slots + 1) if slots else [None]:
                    parts = (aisle, f"{rack:02d}", f"{level:02d}", f"{slot:02d}" if slot else "")
                    code = bin_code(*parts)
                    if code in existing:
                        continue
                    existing.add(code)
                    rows.append(
                        Bin(
                            warehouse=warehouse,
                            aisle=parts[0],
                            rack=parts[1],
                            level=parts[2],
                            slot=parts[3],
                            code=code,
                            created_by=user,
                            updated_by=user,
                        )
                    )
    Bin.objects.bulk_create(rows)
    return len(rows)
