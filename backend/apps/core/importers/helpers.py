"""Aides communes aux imports (emplacements, machines, composants, articles…)."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils.translation import gettext as _

from apps.core.importers import RowError
from apps.core.models import Company, Site
from apps.core.services.imports import normalise

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S")
SPACES = re.compile(r"[\s  ]")


def site_by_code(organisation, raw: str) -> Site:
    site = Site.objects.filter(organisation=organisation, code__iexact=raw.strip()).first()
    if site is None:
        raise RowError("site", _("Site inconnu : %(code)s.") % {"code": raw})
    return site


def parse_date(raw: str, column: str) -> date | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(raw, pattern).date()
        except ValueError:
            continue
    raise RowError(column, _("Date attendue (JJ/MM/AAAA)."))


def parse_decimal(raw: str, column: str) -> Decimal | None:
    raw = SPACES.sub("", raw or "").replace(",", ".")
    if not raw:
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise RowError(column, _("Nombre attendu.")) from None
    if not value.is_finite():
        raise RowError(column, _("Nombre attendu."))
    return value


def parse_int(raw: str, column: str) -> int | None:
    raw = SPACES.sub("", raw or "")
    if not raw:
        return None
    if not re.fullmatch(r"-?\d+", raw):
        raise RowError(column, _("Nombre entier attendu."))
    return int(raw)


def choice(raw: str, choices, column: str) -> str:
    """Valeur d'une liste fixe, donnée par son code ou son libellé (sans casse ni accents)."""
    wanted = normalise(raw or "")
    for value, label in choices:
        if wanted in (normalise(str(value)), normalise(str(label))):
            return value
    raise RowError(column, _("Valeur inconnue : %(value)s.") % {"value": raw})


def parse_attributes(raw: str) -> dict:
    """« code=valeur; code=valeur » → dictionnaire (les valeurs sont converties plus loin)."""
    values: dict = {}
    for part in (piece.strip() for piece in (raw or "").split(";")):
        if not part:
            continue
        code, separator, value = part.partition("=")
        if not separator or not code.strip():
            raise RowError("attributes", _("Format attendu : code=valeur; code=valeur."))
        values[code.strip()] = value.strip()
    return values


def company_by_name_or_code(organisation, raw: str, column: str) -> Company | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    company = Company.objects.filter(
        Q(code__iexact=raw) | Q(name__iexact=raw), organisation=organisation
    ).first()
    if company is None:
        raise RowError(column, _("Tiers inconnu : %(name)s.") % {"name": raw})
    return company


def as_row_error(error: ValidationError, columns: set[str]) -> RowError:
    """Première erreur d'un service, rattachée à sa colonne (`attributes.<code>` → Attributs)."""
    for field, messages in error.message_dict.items():
        message = messages[0] if messages else ""
        if field.startswith("attributes."):
            return RowError("attributes", f"{field.split('.', 1)[1]} : {message}")
        return RowError(field if field in columns else "", message)
    return RowError("", " ".join(error.messages))
