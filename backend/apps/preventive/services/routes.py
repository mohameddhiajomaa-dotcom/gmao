"""Routes d'inspection (lot 16.2) : machines du site visitées dans l'ordre, avec une consigne."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.preventive.models import InspectionRoute, RouteStop


def _stamp(row, actor) -> None:
    if actor is not None:
        row.updated_by = actor
        if row._state.adding:
            row.created_by = actor


@transaction.atomic
def save_route(route: InspectionRoute, *, stops: list[dict], actor=None) -> InspectionRoute:
    errors: dict[str, list[str]] = {}
    route.code = (route.code or "").strip().upper()
    route.name = (route.name or "").strip()
    if not route.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    if not route.name:
        errors["name"] = [_("Ce champ est obligatoire.")]
    duplicate = InspectionRoute.objects.filter(site_id=route.site_id, code__iexact=route.code)
    if not route._state.adding:
        duplicate = duplicate.exclude(pk=route.pk)
    if route.code and duplicate.exists():
        errors["code"] = [_("Ce code existe déjà sur ce site.")]
    if route.location_id and route.location.site_id != route.site_id:
        errors["location"] = [_("La zone doit être sur le site de la route.")]
    seen = set()
    for stop in stops:
        asset = stop["asset"]
        if asset.site_id != route.site_id or asset.node_type != "MACHINE":
            errors["stops"] = [_("Chaque arrêt est une machine du site de la route.")]
        elif asset.status == "DECOMMISSIONED":  # audit, défaut 135
            errors["stops"] = [_("%(code)s est réformée.") % {"code": asset.code}]
        elif asset.pk in seen:
            errors["stops"] = [_("Une machine ne figure qu'une fois sur la route.")]
        seen.add(asset.pk)
    if errors:
        raise ValidationError(errors)
    _stamp(route, actor)
    route.save()
    route.stops.all().delete()
    for index, stop in enumerate(stops, start=1):
        RouteStop.objects.create(
            route=route,
            sequence=index,
            asset=stop["asset"],
            instructions=(stop.get("instructions") or "").strip(),
        )
    return route
