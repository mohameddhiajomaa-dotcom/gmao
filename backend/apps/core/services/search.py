"""Recherche globale (Ctrl+K), tolérante aux accents et aux fautes de frappe.

Chaque module enregistre un fournisseur ; un fournisseur ne renvoie que les objets que
l'utilisateur peut lire (sa permission, son organisation et ses sites).
"""

from collections.abc import Callable
from dataclasses import dataclass

from django.contrib.postgres.search import TrigramWordSimilarity
from django.db.models import Case, IntegerField, Q, QuerySet, Value, When
from django.db.models.functions import Greatest, Length

from apps.core.rbac import has_perm_somewhere

MIN_LENGTH = 2
SIMILARITY_THRESHOLD = 0.4


@dataclass(frozen=True)
class SearchProvider:
    type: str
    label: str
    permission: str
    queryset: Callable[[object], QuerySet]
    fields: tuple[str, ...]
    to_result: Callable[[object], dict]


_providers: dict[str, SearchProvider] = {}


def register(provider: SearchProvider) -> None:
    _providers[provider.type] = provider


def _matches(provider: SearchProvider, user, q: str) -> QuerySet:
    contains = Q()
    for field in provider.fields:
        contains |= Q(**{f"{field}__unaccent__icontains": q})
    # Similarité par mot (« shuler » retrouve « Schuler Pressen GmbH »), seuil explicite :
    # celui de pg_trgm (0,6) écarte des fautes de frappe courantes.
    scores = [TrigramWordSimilarity(q, field) for field in provider.fields]
    rank = Greatest(*scores) if len(scores) > 1 else scores[0]
    # À similarité égale (« pr-400 » est contenu dans tous les codes PR-400-…), la valeur exacte
    # passe d'abord, puis la plus courte : la machine PR-400 avant ses composants.
    exact = Case(
        *[When(**{f"{field}__iexact": q}, then=Value(1)) for field in provider.fields],
        default=Value(0),
        output_field=IntegerField(),
    )
    return (
        provider.queryset(user)
        .annotate(search_rank=rank, search_exact=exact)
        .filter(contains | Q(search_rank__gte=SIMILARITY_THRESHOLD))
        .order_by("-search_exact", "-search_rank", Length(provider.fields[0]))
    )


def run(user, q: str, *, types: set[str] | None = None, limit: int = 5) -> list[dict]:
    q = (q or "").strip()
    if len(q) < MIN_LENGTH:
        return []
    results = []
    for provider in _providers.values():
        if types and provider.type not in types:
            continue
        if not has_perm_somewhere(user, provider.permission):
            continue
        for obj in _matches(provider, user, q)[:limit]:
            results.append(
                {
                    "type": provider.type,
                    "type_label": str(provider.label),
                    **provider.to_result(obj),
                }
            )
    return results
