"""Filtre d'une carte de l'accueil (E43) : sites, familles de machines, machines, période.

Le filtre se lit depuis l'adresse (`?site=…&site=…&family=…&machine=…&period=…&from=…&to=…`) ou
depuis une vue enregistrée (`{"sites": [...], "families": [...], "machines": [...], "period": …,
"from": …, "to": …}`). `parse` refuse une valeur invalide ou non lisible ; `sanitize` la retire
(vue enregistrée devenue périmée). Le titre et les libellés de la carte se composent ici, avec le
calcul, pour ne jamais le contredire."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

from apps.analytics.services.scope import root_key
from apps.assets.models import Asset, AssetClass, AssetStatus, NodeType
from apps.assets.models.classes import AssetClassKind
from apps.core.models import Site
from apps.core.rbac import writable_sites

FIELDS = ("site", "family", "machine", "period")
PERIODS = (
    "this_month",
    "last_month",
    "last_3_months",
    "last_12_months",
    "this_year",
    "custom",
)
PERIOD_LABELS = {
    "this_month": gettext_lazy("mois en cours"),
    "last_month": gettext_lazy("mois précédent"),
    "last_3_months": gettext_lazy("3 derniers mois"),
    "last_12_months": gettext_lazy("12 derniers mois"),
    "this_year": gettext_lazy("année en cours"),
    "custom": gettext_lazy("dates choisies"),
}
READ_PERMS = ("work.view_workorder", "assets.view_asset")
SEPARATOR = " · "


@dataclass(frozen=True)
class WidgetFilters:
    sites: tuple = ()
    families: tuple = ()
    machines: tuple = ()
    period: str = ""
    start: date | None = None
    end: date | None = None

    @property
    def count(self) -> int:
        """Nombre de champs filtrés (le « (3) » du bouton)."""
        return sum(1 for value in (self.sites, self.families, self.machines, self.period) if value)

    @property
    def is_empty(self) -> bool:
        return self.count == 0

    def as_dict(self) -> dict:
        return {
            "sites": [str(value) for value in self.sites],
            "families": [str(value) for value in self.families],
            "machines": [str(value) for value in self.machines],
            "period": self.period,
            "from": self.start.isoformat() if self.start else None,
            "to": self.end.isoformat() if self.end else None,
        }


# Lecture


def _values(data: Mapping, plural: str, singular: str) -> list:
    if hasattr(data, "getlist"):
        return [value for value in data.getlist(singular) + data.getlist(plural) if value]
    value = data.get(plural, data.get(singular)) or []
    return [item for item in (value if isinstance(value, list | tuple) else [value]) if item]


def _uuid(value) -> UUID | None:
    try:
        return UUID(str(value))
    except (TypeError, ValueError):
        return None


def _date(value) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def readable_site_ids(user) -> set:
    """Sites où l'utilisateur lit les OT ou les machines."""
    readable: set = set()
    for perm in READ_PERMS:
        readable |= set(writable_sites(user, perm).values_list("pk", flat=True))
    return readable


def _unique(values: list) -> tuple:
    return tuple(dict.fromkeys(values))


def _read(data: Mapping, *, fields: tuple[str, ...], user, strict: bool) -> WidgetFilters:
    errors: dict[str, list[str]] = {}

    def refuse(key: str, message: str) -> None:
        errors.setdefault(key, []).append(message)

    raw = {
        "site": _values(data, "sites", "site"),
        "family": _values(data, "families", "family"),
        "machine": _values(data, "machines", "machine"),
        "period": data.get("period") or "",
    }
    for field in FIELDS:
        if raw[field] and field not in fields:
            refuse(field, _("Ce champ ne filtre pas cette carte."))
            raw[field] = [] if field != "period" else ""

    readable = readable_site_ids(user)
    sites = []
    for value in raw["site"]:
        found = _uuid(value)
        if found in readable:
            sites.append(found)
        else:
            refuse("site", _("Site inconnu."))

    wanted = [_uuid(value) for value in raw["family"]]
    known = set(
        AssetClass.objects.filter(
            organisation_id=user.organisation_id,
            kind=AssetClassKind.MACHINE_FAMILY,
            pk__in=[value for value in wanted if value],
        ).values_list("pk", flat=True)
    )
    families = [value for value in wanted if value in known]
    if len(families) < len(wanted):
        refuse("family", _("Famille de machines inconnue."))

    wanted = [_uuid(value) for value in raw["machine"]]
    known = set(
        Asset.objects.filter(
            node_type=NodeType.MACHINE,
            site_id__in=readable,
            pk__in=[value for value in wanted if value],
        ).values_list("pk", flat=True)
    )
    machines = [value for value in wanted if value in known]
    if len(machines) < len(wanted):
        refuse("machine", _("Machine inconnue."))

    period, start, end = raw["period"], None, None
    if period and period not in PERIODS:
        refuse("period", _("Période inconnue."))
        period = ""
    if period == "custom":
        start, end = _date(data.get("from")), _date(data.get("to"))
        if start is None or end is None:
            refuse("from", _("Choisissez les deux dates de la période."))
            period, start, end = "", None, None
        elif start > end:
            refuse("from", _("La date de début doit précéder la date de fin."))
            period, start, end = "", None, None

    if strict and errors:
        raise ValidationError(errors)
    return WidgetFilters(
        sites=_unique(sites),
        families=_unique(families),
        machines=_unique(machines),
        period=period,
        start=start,
        end=end,
    )


def parse(data: Mapping, *, fields: tuple[str, ...], user) -> WidgetFilters:
    """Filtre demandé ; toute valeur invalide, non lisible ou hors des champs de la carte est
    refusée (`ValidationError`)."""
    return _read(data, fields=fields, user=user, strict=True)


def sanitize(data: Mapping, *, fields: tuple[str, ...], user) -> WidgetFilters:
    """Filtre d'une vue enregistrée : les valeurs devenues invalides sont retirées."""
    return _read(data or {}, fields=fields, user=user, strict=False)


# Périmètre


def site_ids(user, perm: str, filters: WidgetFilters) -> list:
    """Sites où l'utilisateur détient `perm`, réduits aux sites cochés."""
    ids = list(writable_sites(user, perm).values_list("pk", flat=True))
    if filters.sites:
        chosen = set(filters.sites)
        ids = [value for value in ids if value in chosen]
    return ids


def machine_keys(filters: WidgetFilters) -> frozenset | None:
    """Clés des machines (racines) du filtre : machines cochées dans les familles cochées ;
    familles seules : leurs machines ; rien de coché : `None` (pas de restriction)."""
    if not filters.machines and not filters.families:
        return None
    rows = Asset.all_objects.filter(node_type=NodeType.MACHINE)
    if filters.machines:
        rows = rows.filter(pk__in=filters.machines)
    if filters.families:
        rows = rows.filter(asset_class_id__in=filters.families)
    return frozenset(root_key(path) for path in rows.values_list("path", flat=True))


# Périodes


def _shift(year: int, month: int, delta: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def _month(year: int, month: int, tz: ZoneInfo) -> datetime:
    return datetime(year, month, 1, tzinfo=tz)


def _day(day: date, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=tz)


def bounds(filters: WidgetFilters, *, tz: ZoneInfo, now: datetime) -> tuple | None:
    """Début et fin de la période choisie ; `None` sans période."""
    local = now.astimezone(tz)
    year, month = local.year, local.month
    match filters.period:
        case "this_month":
            return _month(year, month, tz), now
        case "last_month":
            return _month(*_shift(year, month, -1), tz), _month(year, month, tz)
        case "last_3_months":
            return _month(*_shift(year, month, -2), tz), now
        case "last_12_months":
            return _month(*_shift(year, month, -11), tz), now
        case "this_year":
            return datetime(year, 1, 1, tzinfo=tz), now
        case "custom":
            return _day(filters.start, tz), _day(filters.end + timedelta(days=1), tz)
    return None


def _year_before(moment: datetime) -> datetime:
    try:
        return moment.replace(year=moment.year - 1)
    except ValueError:  # 29 février
        return moment.replace(year=moment.year - 1, day=28)


def previous_bounds(filters: WidgetFilters, *, tz: ZoneInfo, now: datetime) -> tuple | None:
    """Période précédente de même durée (voir le plan) ; `None` sans période."""
    local = now.astimezone(tz)
    year, month = local.year, local.month
    months = {"this_month": (-1, 0), "last_month": (-2, -1), "last_3_months": (-5, -2)}
    months["last_12_months"] = (-23, -11)
    if filters.period in months:
        first, last = months[filters.period]
        return _month(*_shift(year, month, first), tz), _month(*_shift(year, month, last), tz)
    if filters.period == "this_year":
        return datetime(year - 1, 1, 1, tzinfo=tz), _year_before(local)
    if filters.period == "custom":
        days = (filters.end - filters.start).days + 1
        return _day(filters.start - timedelta(days=days), tz), _day(filters.start, tz)
    return None


# Titre et libellés


def period_label(filters: WidgetFilters) -> str:
    if filters.period == "custom":
        return _("du %(start)s au %(end)s") % {
            "start": filters.start.strftime("%d/%m/%Y"),
            "end": filters.end.strftime("%d/%m/%Y"),
        }
    return str(PERIOD_LABELS.get(filters.period, ""))


def _names(names: list[str], singular: str, plural: str) -> str:
    if len(names) > 2:
        return ngettext(singular, plural, len(names)) % {"count": len(names)}
    return ", ".join(names)


def title(base: str, short: str, filters: WidgetFilters, *, user) -> str:
    """« Indicateurs — Usine de Sfax · Presse · 3 derniers mois » ; sans filtre : `base`."""
    if filters.is_empty:
        return str(base)
    parts = []
    if filters.sites:
        names = list(
            Site.objects.filter(pk__in=filters.sites)
            .order_by("code")
            .values_list("name", flat=True)
        )
        parts.append(_names(names, "%(count)s site", "%(count)s sites"))
    if filters.families:
        names = list(
            AssetClass.objects.filter(pk__in=filters.families)
            .order_by("name")
            .values_list("name", flat=True)
        )
        parts.append(_names(names, "%(count)s famille", "%(count)s familles"))
    if filters.machines:
        names = list(
            Asset.all_objects.filter(pk__in=filters.machines)
            .order_by("code")
            .values_list("code", flat=True)
        )
        parts.append(_names(names, "%(count)s machine", "%(count)s machines"))
    if filters.period:
        parts.append(period_label(filters))
    return f"{short} — {SEPARATOR.join(parts)}"


def value_label(name: str, filters: WidgetFilters, *, previous: bool = False) -> str:
    """« MTBF (3 derniers mois) » ou « MTBF (période précédente) »."""
    if previous:
        return _("%(name)s (période précédente)") % {"name": name}
    return f"{name} ({period_label(filters)})"


# Valeurs possibles


def options(fields: tuple[str, ...], *, user) -> dict:
    """Valeurs proposées dans la fenêtre du filtre, limitées aux sites lisibles."""
    readable = readable_site_ids(user)
    result: dict[str, list] = {"sites": [], "families": [], "machines": [], "periods": []}
    machines = (
        Asset.objects.filter(node_type=NodeType.MACHINE, site_id__in=readable)
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .order_by("code")
    )
    if "site" in fields:
        result["sites"] = [
            {"id": pk, "label": name}
            for pk, name in Site.objects.filter(pk__in=readable)
            .order_by("code")
            .values_list("pk", "name")
        ]
    if "family" in fields:
        result["families"] = [
            {"id": pk, "label": name}
            for pk, name in AssetClass.objects.filter(pk__in=machines.values("asset_class_id"))
            .order_by("name")
            .values_list("pk", "name")
        ]
    if "machine" in fields:
        result["machines"] = [
            {"id": pk, "label": f"{code} — {name}", "site": site, "family": family}
            for pk, code, name, site, family in machines.values_list(
                "pk", "code", "name", "site_id", "asset_class_id"
            )
        ]
    if "period" in fields:
        result["periods"] = [{"code": code, "label": str(PERIOD_LABELS[code])} for code in PERIODS]
    return result
