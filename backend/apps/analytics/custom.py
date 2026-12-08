"""Widgets sur mesure (bloc 4.1, E67) : sources, validation et calcul.

Une source est une liste filtrable du moteur de filtres (E62) : son queryset est limité au
périmètre de l'utilisateur qui regarde (jamais de l'auteur), puis filtré par l'arbre ``where``.
Affichages : Nombre, Répartition (par valeur d'un champ choix / référence), Évolution (par mois
d'un champ date), Liste (5 premières lignes)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db.models import Avg, Count, DecimalField, QuerySet, Sum, Value
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common import conditions as c
from apps.common.api.condition_filter import ensure_registered

BREAKDOWN_LIMIT = 8
LIST_LIMIT = 5
MONTHS = (6, 12, 24)


@dataclass(frozen=True)
class Source:
    perm: str
    queryset: Callable[[], QuerySet]
    site_lookup: str | None = "site_id"
    organisation_lookup: str = "site__organisation"
    item: Callable[[Any], dict] | None = None
    order: tuple[str, ...] = ("-created_at",)


def _work_orders():
    from apps.work.models import WorkOrder

    return WorkOrder.objects.all()


def _work_requests():
    from apps.work.models import WorkRequest

    return WorkRequest.objects.all()


def _assets():
    from apps.assets.models import Asset

    return Asset.objects.all()


def _items():
    from apps.inventory.models import Item

    return Item.objects.all()


def _stock():
    from apps.inventory.models import ItemStock

    return ItemStock.objects.select_related("item", "warehouse")


def _pm_plans():
    from apps.preventive.models import PMPlan

    return PMPlan.objects.all()


SOURCES: dict[str, Source] = {
    "work_orders": Source(
        "work.view_workorder",
        _work_orders,
        item=lambda row: {"id": row.pk, "code": row.code, "label": row.title, "link": "work_order"},
    ),
    "work_requests": Source(
        "work.view_workrequest",
        _work_requests,
        item=lambda row: {"id": row.pk, "code": row.code, "label": row.title, "link": "request"},
    ),
    "assets": Source(
        "assets.view_asset",
        _assets,
        item=lambda row: {"id": row.pk, "code": row.code, "label": row.name, "link": "asset"},
        order=("code",),
    ),
    "items": Source(
        "inventory.view_item",
        _items,
        site_lookup=None,
        organisation_lookup="organisation",
        item=lambda row: {"id": row.pk, "code": row.code, "label": row.name, "link": "item"},
        order=("code",),
    ),
    "stock": Source(
        "inventory.view_itemstock",
        _stock,
        site_lookup="warehouse__site_id",
        organisation_lookup="warehouse__site__organisation",
        item=lambda row: {
            "id": row.item_id,
            "code": row.item.code,
            "label": f"{row.item.name} · {row.warehouse.code}",
            "link": "item",
        },
        order=("item__code",),
    ),
    "pm_plans": Source(
        "preventive.view_pmplan",
        _pm_plans,
        item=lambda row: {"id": row.pk, "code": row.code, "label": row.name, "link": "pm_plan"},
        order=("next_due_date", "code"),
    ),
}


def context_for(user, now: datetime | None = None) -> c.Context:
    organisation = getattr(user, "organisation", None)
    zone = ZoneInfo(getattr(organisation, "timezone", "") or "Africa/Tunis")
    return c.Context(user=user, site_id=None, now=now or timezone.now(), zone=zone)


def scoped(source: Source, user) -> QuerySet:
    """Lignes de la source que l'utilisateur a le droit de voir."""
    from apps.core.api.base import scope_queryset
    from apps.core.rbac import has_perm_somewhere

    rows = source.queryset()
    if source.site_lookup is None:
        if not has_perm_somewhere(user, source.perm):
            return rows.none()
        return rows.filter(**{source.organisation_lookup: user.organisation_id})
    return scope_queryset(
        rows,
        user,
        source.perm,
        site_id_lookup=source.site_lookup,
        organisation_lookup=source.organisation_lookup,
    )


def _error(field: str, message: str) -> ValidationError:
    return ValidationError({field: [message]})


def _field(schema: c.Schema, key: str, types: tuple[str, ...], name: str) -> c.Field:
    try:
        field = schema.field(key)
    except KeyError:
        raise _error(name, _("Champ inconnu : %(key)s.") % {"key": key}) from None
    if field.type not in types or field.lookup is None or field.q is not None:
        raise _error(name, _("Ce champ ne convient pas : %(label)s.") % {"label": field.label})
    return field


def validate(data: dict, user=None) -> dict:
    """Vérifie une définition (source, filtre, affichage, champs) ; renvoie les champs utiles."""
    ensure_registered()
    resource = data.get("resource")
    if resource not in SOURCES:
        raise _error("resource", _("Source inconnue."))
    schema = c.get_schema(resource)
    where = data.get("where") or {"op": "and", "rules": []}
    c.build_q(schema, where, context_for(user))  # filtre lisible (lève ValidationError)
    display = data.get("display")
    if display == "BREAKDOWN":
        _field(schema, data.get("group_by") or "", ("choice", "ref"), "group_by")
    if display == "TREND":
        _field(schema, data.get("date_field") or "", ("date", "datetime"), "date_field")
        if int(data.get("months") or 12) not in MONTHS:
            raise _error("months", _("6, 12 ou 24 mois."))
    if data.get("measure", "COUNT") != "COUNT":
        _field(schema, data.get("measure_field") or "", ("number",), "measure_field")
    return {**data, "where": where}


def _aggregate(widget) -> Any:
    if widget.measure == "COUNT":
        return Count("pk", distinct=True)
    lookup = c.get_schema(widget.resource).field(widget.measure_field).lookup
    function = Sum if widget.measure == "SUM" else Avg
    return Coalesce(
        function(lookup),
        Value(0),
        output_field=DecimalField(max_digits=20, decimal_places=3),
    )


def _number(value) -> float:
    return round(float(value or 0), 3)


def _labels(field: c.Field, keys: list, ctx: c.Context) -> dict:
    if field.type == "choice":
        return {str(code): str(label) for code, label in field.choices or []}
    if field.options is None:
        return {}
    rows = field.options(ctx, "").filter(pk__in=[key for key in keys if key is not None])
    return {str(row.pk): field.label_of(row) for row in rows}


def _month_starts(months: int, ctx: c.Context) -> list[date]:
    today = ctx.today
    starts = []
    year, month = today.year, today.month
    for _index in range(months):
        starts.append(date(year, month, 1))
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return list(reversed(starts))


def compute(widget, user) -> dict:
    """Données du widget pour `user` : total, répartition, évolution ou liste."""
    ensure_registered()
    source = SOURCES[widget.resource]
    schema = c.get_schema(widget.resource)
    ctx = context_for(user)
    visible = scoped(source, user)
    q, _distinct = c.build_q(schema, widget.where or {"op": "and", "rules": []}, ctx)
    # Sous-requête : pas de doublon quand le filtre traverse une relation multiple.
    rows = source.queryset().filter(pk__in=visible.filter(q).values("pk"))
    total = _number(rows.aggregate(value=_aggregate(widget))["value"])
    result: dict = {"total": total, "values": [], "series": [], "items": []}
    if widget.display == "BREAKDOWN":
        field = schema.field(widget.group_by)
        grouped = list(
            rows.order_by()
            .values(field.lookup)
            .annotate(value=_aggregate(widget))
            .order_by("-value")[:BREAKDOWN_LIMIT]
        )
        keys = [row[field.lookup] for row in grouped]
        labels = _labels(field, keys, ctx)
        result["values"] = [
            {
                "key": "" if row[field.lookup] is None else str(row[field.lookup]),
                "label": _("(vide)")
                if row[field.lookup] in (None, "")
                else labels.get(str(row[field.lookup]), str(row[field.lookup])),
                "value": _number(row["value"]),
            }
            for row in grouped
        ]
    elif widget.display == "TREND":
        field = schema.field(widget.date_field)
        starts = _month_starts(widget.months or 12, ctx)
        first = starts[0]
        lower = (
            datetime.combine(first, time.min, tzinfo=ctx.zone)
            if field.type == "datetime"
            else first
        )
        trunc = (
            TruncMonth(field.lookup, tzinfo=ctx.zone)
            if field.type == "datetime"
            else TruncMonth(field.lookup)
        )
        grouped = (
            rows.filter(**{f"{field.lookup}__gte": lower})
            .order_by()
            .annotate(month=trunc)
            .values("month")
            .annotate(value=_aggregate(widget))
        )
        by_month = {}
        for row in grouped:
            month = row["month"]
            day = month.date() if isinstance(month, datetime) else month
            by_month[day.replace(day=1)] = _number(row["value"])
        result["series"] = [
            {"month": start.isoformat(), "value": by_month.get(start, 0.0)} for start in starts
        ]
    elif widget.display == "LIST":
        result["items"] = [source.item(row) for row in rows.order_by(*source.order)[:LIST_LIMIT]]
    return result
