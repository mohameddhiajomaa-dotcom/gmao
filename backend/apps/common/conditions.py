"""Filtres sur mesure (bloc 6.3, E62) : un arbre ET / OU de règles typées, traduit en `Q`.

Arbre : ``{"op": "and"|"or", "rules": [règle | groupe]}`` ; règle :
``{"field": clé, "operator": opérateur, "value": valeur}``. Profondeur ≤ 3, au plus 40 règles.
Chaque liste déclare son `Schema` (champs typés) et l'inscrit par `register` ; le filtre DRF
`ConditionFilterBackend` (``apps.common.api.conditions``) lit le paramètre ``where``.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db.models import Model, Q, QuerySet
from django.utils.translation import gettext as _

MAX_DEPTH = 3
MAX_RULES = 40

OPERATORS: dict[str, list[str]] = {
    "ref": ["in", "not_in", "empty", "not_empty"],
    "choice": ["in", "not_in", "empty", "not_empty"],
    "tree": ["in_tree", "not_in_tree"],
    "text": ["contains", "not_contains", "eq", "starts", "empty", "not_empty"],
    "number": ["eq", "ne", "lt", "lte", "gt", "gte", "between", "empty", "not_empty"],
    "date": [
        "on",
        "before",
        "after",
        "between",
        "past",
        "next_days",
        "last_days",
        "empty",
        "not_empty",
    ],
    "bool": ["is_true", "is_false"],
}
OPERATORS["datetime"] = OPERATORS["date"]
NO_VALUE = {"empty", "not_empty", "past", "is_true", "is_false"}


@dataclass
class Context:
    """Qui filtre, sur quel site, et à quel instant (dates relatives au fuseau `zone`)."""

    user: Any
    site_id: Any
    now: datetime
    zone: ZoneInfo

    @property
    def today(self) -> date:
        return self.now.astimezone(self.zone).date()


@dataclass
class Field:
    """Champ filtrable d'une liste.

    `lookup` : chemin ORM ; `q(operator, value, ctx)` : construction sur mesure (prioritaire) ;
    `choices` : valeurs fixes (``choice``) ; `options(ctx, search)` : queryset des valeurs d'un
    ``ref`` ou des nœuds d'un ``tree`` ; `tree_paths` : chemins ``path`` des nœuds (OU) ;
    `many` : relation multiple (``distinct`` nécessaire) ; `suggest` : recherche intelligente."""

    key: str
    label: str
    group: str
    type: str
    lookup: str | None = None
    q: Callable[[str, Any, Context], Q] | None = None
    choices: list[tuple[str, str]] | None = None
    options: Callable[[Context, str], QuerySet] | None = None
    option_label: Callable[[Model], str] | None = None
    tree_paths: tuple[str, ...] = ()
    many: bool = False
    suggest: bool = False
    operators: list[str] | None = None
    search: tuple[str, ...] = ("code", "name")

    def allowed(self) -> list[str]:
        return self.operators or OPERATORS[self.type]

    def label_of(self, row: Model) -> str:
        if self.option_label is not None:
            return self.option_label(row)
        code, name = getattr(row, "code", ""), getattr(row, "name", "") or str(row)
        return f"{code} — {name}" if code and name and code != name else str(name or code)


@dataclass
class Schema:
    resource: str
    fields: list[Field] = field(default_factory=list)

    def field(self, key: str) -> Field:
        for candidate in self.fields:
            if candidate.key == key:
                return candidate
        raise KeyError(key)


_registry: dict[str, Schema] = {}


def register(schema: Schema) -> Schema:
    _registry[schema.resource] = schema
    return schema


def get_schema(resource: str) -> Schema:
    return _registry[resource]


def _error(message: str) -> ValidationError:
    return ValidationError({"where": [message]})


def parse_where(raw: str) -> dict:
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        raise _error(_("Filtre illisible (JSON attendu).")) from None
    if not isinstance(value, dict):
        raise _error(_("Filtre illisible : un groupe {op, rules} est attendu."))
    return value


# Valeurs ------------------------------------------------------------------------------------


def _ids(value) -> list[str]:
    if not isinstance(value, list) or not value:
        raise _error(_("Choisissez au moins une valeur."))
    result = []
    for item in value:
        try:
            result.append(str(uuid.UUID(str(item))))
        except ValueError:
            raise _error(_("Identifiant invalide : %(value)s.") % {"value": item}) from None
    return result


def _choices(spec: Field, value) -> list[str]:
    if not isinstance(value, list) or not value:
        raise _error(_("Choisissez au moins une valeur."))
    allowed = {str(code) for code, _label in spec.choices or []}
    values = [str(item) for item in value]
    unknown = [item for item in values if item not in allowed]
    if unknown:
        raise _error(
            _("Valeur inconnue pour %(field)s : %(value)s.")
            % {
                "field": spec.label,
                "value": ", ".join(unknown),
            }
        )
    return values


def _number(value) -> Decimal:
    try:
        return Decimal(str(value).replace(",", "."))
    except (InvalidOperation, ValueError):
        raise _error(_("Nombre attendu : %(value)s.") % {"value": value}) from None


def _day(value) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise _error(_("Date attendue (AAAA-MM-JJ) : %(value)s.") % {"value": value}) from None


def _pair(value, convert) -> tuple:
    if not isinstance(value, list | tuple) or len(value) != 2:
        raise _error(_("Deux valeurs attendues (de … à …)."))
    return convert(value[0]), convert(value[1])


def _days_count(value) -> int:
    try:
        count = int(value)
    except (TypeError, ValueError):
        raise _error(_("Nombre de jours attendu.")) from None
    if count < 0 or count > 3650:
        raise _error(_("Nombre de jours hors limites."))
    return count


# Règles -------------------------------------------------------------------------------------


def _start_of(day: date, ctx: Context) -> datetime:
    return datetime.combine(day, datetime.min.time(), tzinfo=ctx.zone)


def _date_q(spec: Field, operator: str, value, ctx: Context) -> Q:
    lookup = spec.lookup
    is_datetime = spec.type == "datetime"

    def bound(day: date, *, end: bool = False):
        if not is_datetime:
            return day
        return _start_of(day + timedelta(days=1), ctx) if end else _start_of(day, ctx)

    if operator == "on":
        day = _day(value)
        if not is_datetime:
            return Q(**{lookup: day})
        return Q(**{f"{lookup}__gte": bound(day), f"{lookup}__lt": bound(day, end=True)})
    if operator == "before":
        return Q(**{f"{lookup}__lt": bound(_day(value))})
    if operator == "after":
        day = _day(value)
        if not is_datetime:
            return Q(**{f"{lookup}__gt": day})
        return Q(**{f"{lookup}__gte": bound(day, end=True)})
    if operator == "between":
        first, last = _pair(value, _day)
        if not is_datetime:
            return Q(**{f"{lookup}__gte": first, f"{lookup}__lte": last})
        return Q(**{f"{lookup}__gte": bound(first), f"{lookup}__lt": bound(last, end=True)})
    now = ctx.now if is_datetime else ctx.today
    if operator == "past":
        return Q(**{f"{lookup}__lt": now})
    count = _days_count(value)
    if operator == "next_days":
        return Q(**{f"{lookup}__gte": now, f"{lookup}__lte": now + timedelta(days=count)})
    return Q(**{f"{lookup}__gte": now - timedelta(days=count), f"{lookup}__lte": now})


def _tree_q(spec: Field, operator: str, value, ctx: Context) -> Q:
    ids = _ids(value)
    nodes = list(spec.options(ctx, "").filter(pk__in=ids)) if spec.options else []
    if len(nodes) != len(set(ids)):
        raise _error(_("Valeur inconnue pour %(field)s.") % {"field": spec.label})
    q = Q()
    for node in nodes:
        for path in spec.tree_paths:
            q |= Q(**{f"{path}__startswith": node.path})
    return q if operator == "in_tree" else ~q


def _empty_q(spec: Field) -> Q:
    if spec.type == "text":
        return Q(**{spec.lookup: ""}) | Q(**{f"{spec.lookup}__isnull": True})
    return Q(**{f"{spec.lookup}__isnull": True})


def _rule_q(spec: Field, operator: str, value, ctx: Context) -> Q:
    if spec.q is not None:
        return spec.q(operator, value, ctx)
    if operator == "empty":
        return _empty_q(spec)
    if operator == "not_empty":
        return ~_empty_q(spec)
    lookup = spec.lookup
    if spec.type == "tree":
        return _tree_q(spec, operator, value, ctx)
    if spec.type in ("ref", "choice"):
        values = _ids(value) if spec.type == "ref" else _choices(spec, value)
        q = Q(**{f"{lookup}__in": values})
        return q if operator == "in" else ~q
    if spec.type == "text":
        text = str(value or "").strip()
        if not text:
            raise _error(_("Texte attendu pour %(field)s.") % {"field": spec.label})
        if operator == "contains":
            return Q(**{f"{lookup}__icontains": text})
        if operator == "not_contains":
            return ~Q(**{f"{lookup}__icontains": text})
        if operator == "eq":
            return Q(**{f"{lookup}__iexact": text})
        return Q(**{f"{lookup}__istartswith": text})
    if spec.type == "number":
        if operator == "between":
            first, last = _pair(value, _number)
            return Q(**{f"{lookup}__gte": first, f"{lookup}__lte": last})
        number = _number(value)
        if operator == "ne":
            return ~Q(**{lookup: number})
        suffix = {"eq": "", "lt": "__lt", "lte": "__lte", "gt": "__gt", "gte": "__gte"}[operator]
        return Q(**{f"{lookup}{suffix}": number})
    if spec.type in ("date", "datetime"):
        return _date_q(spec, operator, value, ctx)
    if spec.type == "bool":
        return Q(**{lookup: operator == "is_true"})
    raise _error(_("Type de champ inconnu."))


def _walk(schema: Schema, node, ctx: Context, depth: int, counter: list[int]) -> tuple[Q, bool]:
    if not isinstance(node, dict):
        raise _error(_("Règle illisible."))
    if "rules" in node:
        if depth > MAX_DEPTH:
            raise _error(_("Trop de groupes imbriqués (3 niveaux au plus)."))
        op = node.get("op", "and")
        if op not in ("and", "or"):
            raise _error(_("Opérateur de groupe inconnu : %(op)s.") % {"op": op})
        rules = node.get("rules")
        if not isinstance(rules, list):
            raise _error(_("Règles attendues dans le groupe."))
        q, many = Q(), False
        for child in rules:
            child_q, child_many = _walk(schema, child, ctx, depth + 1, counter)
            many = many or child_many
            if not child_q:
                continue
            q = (q & child_q) if op == "and" else (q | child_q)
        return q, many
    counter[0] += 1
    if counter[0] > MAX_RULES:
        raise _error(_("Trop de conditions (40 au plus)."))
    key, operator = node.get("field"), node.get("operator")
    try:
        spec = schema.field(str(key))
    except KeyError:
        raise _error(_("Champ inconnu : %(field)s.") % {"field": key}) from None
    if operator not in spec.allowed():
        raise _error(
            _("Condition « %(operator)s » impossible pour %(field)s.")
            % {"operator": operator, "field": spec.label}
        )
    value = None if operator in NO_VALUE else node.get("value")
    return _rule_q(spec, operator, value, ctx), spec.many


def build_q(schema: Schema, tree, ctx: Context) -> tuple[Q, bool]:
    """`Q` de l'arbre et `True` s'il faut un ``distinct()`` (relation multiple)."""
    if not isinstance(tree, dict) or "rules" not in tree:
        raise _error(_("Filtre illisible : un groupe {op, rules} est attendu."))
    return _walk(schema, tree, ctx, 1, [0])


def fields_of(schema: Schema) -> Iterable[Field]:
    return schema.fields


# Aides pour déclarer les schémas -----------------------------------------------------------


def choices_of(enum) -> list[tuple[str, str]]:
    """Choix d'un `TextChoices` (libellés traduits à la lecture)."""
    return list(enum.choices)


def organisation_of(ctx: Context):
    return getattr(ctx.user, "organisation_id", None)


def option_rows(spec: Field, ctx: Context, search: str, limit: int = 50) -> list[Model]:
    """Options d'un champ ``ref`` / ``tree`` filtrées par la recherche (au plus `limit`)."""
    if spec.options is None:
        return []
    rows = spec.options(ctx, search)
    text = search.strip()
    if text and spec.search:
        q = Q()
        for name in spec.search:
            q |= Q(**{f"{name}__icontains": text})
        rows = rows.filter(q)
    return list(rows[:limit])
