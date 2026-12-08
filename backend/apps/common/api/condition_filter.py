"""Filtre DRF ``?where=`` du filtre sur mesure (bloc 6.3, E62).

Module séparé des vues : il est chargé par ``DEFAULT_FILTER_BACKENDS`` pendant l'import de
``rest_framework.generics`` et ne doit importer ni vues ni ``drf_spectacular``."""

from __future__ import annotations

from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.filters import BaseFilterBackend

from apps.common import conditions as c

_loaded = False


def ensure_registered() -> None:
    """Inscrit les schémas des listes (une fois, à la première utilisation)."""
    global _loaded
    if _loaded:
        return
    from apps.assets.conditions import register_conditions as assets
    from apps.inventory.conditions import register_conditions as items
    from apps.inventory.conditions_stock import register_conditions as stock
    from apps.people.conditions import register_conditions as people
    from apps.preventive.conditions import register_conditions as preventive
    from apps.work.conditions import register_conditions as work

    for register in (work, assets, items, people, stock, preventive):
        register()
    _loaded = True


def context_of(request) -> c.Context:
    organisation = getattr(request.user, "organisation", None)
    zone = ZoneInfo(getattr(organisation, "timezone", "") or "Africa/Tunis")
    return c.Context(
        user=request.user,
        site_id=request.query_params.get("site") or None,
        now=timezone.now(),
        zone=zone,
    )


def to_drf(error: DjangoValidationError) -> ValidationError:
    return ValidationError(error.message_dict if hasattr(error, "error_dict") else error.messages)


class ConditionFilterBackend(BaseFilterBackend):
    """Applique ``?where=<arbre JSON>`` aux vues qui déclarent `condition_schema`."""

    def filter_queryset(self, request, queryset, view):
        resource = getattr(view, "condition_schema", None)
        raw = request.query_params.get("where")
        if not resource or not raw:
            return queryset
        ensure_registered()
        try:
            tree = c.parse_where(raw)
            q, distinct = c.build_q(c.get_schema(resource), tree, context_of(request))
        except DjangoValidationError as error:
            raise to_drf(error) from None
        rows = queryset.filter(q)
        return rows.distinct() if distinct else rows

    def get_schema_operation_parameters(self, view):
        if not getattr(view, "condition_schema", None):
            return []
        return [
            {
                "name": "where",
                "required": False,
                "in": "query",
                "description": "Filtre sur mesure : arbre JSON {op, rules} (bloc 6.3).",
                "schema": {"type": "string"},
            }
        ]
