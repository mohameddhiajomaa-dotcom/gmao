"""Numérotation paramétrable (SPEC § 1 : « OT-2026-00001, DI-…, DA-…, BC-… »).

Jetons d'un modèle : {YYYY}, {YY}, {SITE}, {SEQ:n} (n de 1 à 9, complété par des zéros,
jamais tronqué), {FAM} et {SFAM} (fournis par l'appelant, ex. codification des articles).
"""

import re
from collections.abc import Mapping
from datetime import date
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models import NumberingSequence, ResetPolicy, Site

TOKEN = re.compile(r"\{([^{}]*)\}")
SEQ = re.compile(r"SEQ:(\d+)")
CALLER_TOKENS = ("FAM", "SFAM")
FIXED_TOKENS = ("YYYY", "YY", "SITE")
SAMPLE_TOKENS = {"FAM": "FAM", "SFAM": "SFAM"}


def validate_pattern(pattern: str) -> None:
    stripped = TOKEN.sub("", pattern)
    if "{" in stripped or "}" in stripped:
        raise ValidationError(_("Accolade non fermée dans le modèle."))
    counters = 0
    for token in TOKEN.findall(pattern):
        match = SEQ.fullmatch(token)
        if match:
            counters += 1
            if not 1 <= int(match.group(1)) <= 9:
                raise ValidationError(_("La largeur du compteur va de 1 à 9 chiffres."))
        elif token not in FIXED_TOKENS + CALLER_TOKENS:
            raise ValidationError(
                _("Élément inconnu dans le modèle : {%(token)s}.") % {"token": token}
            )
    if counters != 1:
        raise ValidationError(_("Le modèle doit contenir exactement un compteur {SEQ:n}."))


def format_code(
    pattern: str,
    *,
    value: int,
    at: date,
    site_code: str = "",
    tokens: Mapping[str, str] | None = None,
) -> str:
    tokens = tokens or {}

    def replace(match: re.Match) -> str:
        name = match.group(1)
        seq = SEQ.fullmatch(name)
        if seq:
            return str(value).zfill(int(seq.group(1)))
        if name == "YYYY":
            return f"{at.year:04d}"
        if name == "YY":
            return f"{at.year % 100:02d}"
        if name == "SITE" and site_code:
            return site_code
        if name in tokens:
            return str(tokens[name])
        raise BusinessRuleError(
            _("La numérotation attend une valeur pour {%(token)s}.") % {"token": name},
            code="numbering_token_missing",
        )

    return TOKEN.sub(replace, pattern)


def _number_for(sequence: NumberingSequence, at: date) -> int:
    if sequence.reset_policy == ResetPolicy.YEARLY and sequence.current_period != at.year:
        return 1
    return sequence.next_value


def _locked(organisation_id, object_type, scope_key, site):
    candidates = NumberingSequence.objects.select_for_update().filter(
        organisation_id=organisation_id, object_type=object_type, scope_key=scope_key
    )
    if site is not None:
        own = candidates.filter(site=site).first()
        if own is not None:
            return own
    return candidates.filter(site__isnull=True).first()


def _missing() -> BusinessRuleError:
    return BusinessRuleError(
        _("Aucune numérotation n'est définie pour ce type d'objet."), code="numbering_missing"
    )


def _scoped_from_base(organisation_id, object_type, scope_key, site):
    """Crée la séquence d'une portée à partir de la séquence de base (même modèle)."""
    base = _locked(organisation_id, object_type, "", site)
    if base is None:
        raise _missing()
    try:
        with transaction.atomic():
            NumberingSequence.objects.get_or_create(
                organisation_id=organisation_id,
                site=base.site,
                object_type=object_type,
                scope_key=scope_key,
                defaults={"pattern": base.pattern, "reset_policy": base.reset_policy},
            )
    except IntegrityError:
        pass  # créée au même instant par un autre appel : on la relit ci-dessous
    return _locked(organisation_id, object_type, scope_key, base.site)


@transaction.atomic
def next_code(
    organisation_id: UUID,
    object_type: str,
    *,
    site: Site | None = None,
    scope_key: str = "",
    tokens: Mapping[str, str] | None = None,
    at: date | None = None,
) -> str:
    """Prochain code, consommé. Deux appels simultanés n'obtiennent jamais le même."""
    at = at or timezone.localdate()
    sequence = _locked(organisation_id, object_type, scope_key, site)
    if sequence is None and scope_key:
        sequence = _scoped_from_base(organisation_id, object_type, scope_key, site)
    if sequence is None:
        raise _missing()
    number = _number_for(sequence, at)
    period = at.year if sequence.reset_policy == ResetPolicy.YEARLY else None
    # QuerySet.update() : la consommation d'un numéro ne remplit pas le journal d'audit.
    NumberingSequence.objects.filter(pk=sequence.pk).update(
        next_value=number + 1, current_period=period
    )
    return format_code(
        sequence.pattern,
        value=number,
        at=at,
        site_code=site.code if site is not None else "",
        tokens=tokens,
    )


def peek_code(sequence: NumberingSequence, *, at: date | None = None) -> str:
    """Prochain code sans le consommer (jetons d'exemple pour FAM, SFAM et SITE)."""
    at = at or timezone.localdate()
    site_code = sequence.site.code if sequence.site_id else "SITE"
    return format_code(
        sequence.pattern,
        value=_number_for(sequence, at),
        at=at,
        site_code=site_code,
        tokens=SAMPLE_TOKENS,
    )
