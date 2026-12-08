"""Valeurs par défaut d'une organisation : listes de valeurs, unités et numérotation.

Idempotent et non destructif : une valeur existante n'est jamais écrasée, une valeur
supprimée (logiquement) n'est jamais recréée. Appelé à la création d'une organisation et
après chaque `migrate` (les lots suivants ajoutent ainsi leurs valeurs aux bases existantes).
"""

from django.db import transaction

from apps.core.lookup_domains import DOMAINS
from apps.core.models import (
    LookupValue,
    NumberingSequence,
    ObjectType,
    Organisation,
    QuantityKind,
    ResetPolicy,
    UnitOfMeasure,
)

DEFAULT_UNITS = (
    ("pce", "Pièce", QuantityKind.COUNT),
    ("boîte", "Boîte", QuantityKind.COUNT),
    ("kg", "Kilogramme", QuantityKind.MASS),
    ("L", "Litre", QuantityKind.VOLUME),
    ("m", "Mètre", QuantityKind.LENGTH),
    ("h", "Heure", QuantityKind.TIME),
    ("cycle", "Cycle", QuantityKind.COUNT),
    ("bar", "Bar", QuantityKind.PRESSURE),
    ("°C", "Degré Celsius", QuantityKind.TEMPERATURE),
)


DEFAULT_SEQUENCES = (
    (ObjectType.WO, "OT-{YYYY}-{SEQ:5}", ResetPolicy.YEARLY),
    (ObjectType.WR, "DI-{YYYY}-{SEQ:5}", ResetPolicy.YEARLY),
    (ObjectType.PR, "DA-{YYYY}-{SEQ:5}", ResetPolicy.YEARLY),
    (ObjectType.PO, "BC-{YYYY}-{SEQ:5}", ResetPolicy.YEARLY),
    (ObjectType.RFQ, "DP-{YYYY}-{SEQ:5}", ResetPolicy.YEARLY),
    (ObjectType.RCPT, "REC-{YYYY}-{SEQ:5}", ResetPolicy.YEARLY),
    (ObjectType.NC, "NC-{YYYY}-{SEQ:5}", ResetPolicy.YEARLY),
    (ObjectType.COUNT, "INV-{YYYY}-{SEQ:5}", ResetPolicy.YEARLY),
    (ObjectType.REPAIR, "REP-{YYYY}-{SEQ:5}", ResetPolicy.YEARLY),
    (ObjectType.FMEA, "AMDEC-{SEQ:5}", ResetPolicy.NEVER),
    (ObjectType.INCIDENT, "INC-{YYYY}-{SEQ:5}", ResetPolicy.YEARLY),
    (ObjectType.ITEM, "{FAM}-{SFAM}-{SEQ:5}", ResetPolicy.NEVER),
    (ObjectType.PM, "PM-{SEQ:5}", ResetPolicy.NEVER),
    (ObjectType.COMPANY, "TI-{SEQ:5}", ResetPolicy.NEVER),
)


def _ensure_sequences(organisation: Organisation) -> None:
    existing = set(
        NumberingSequence.objects.filter(
            organisation=organisation, site__isnull=True, scope_key=""
        ).values_list("object_type", flat=True)
    )
    for object_type, pattern, policy in DEFAULT_SEQUENCES:
        if object_type not in existing:
            NumberingSequence.objects.create(
                organisation=organisation,
                object_type=object_type,
                pattern=pattern,
                reset_policy=policy,
            )


def _ensure_lookups(organisation: Organisation) -> None:
    existing = set(
        LookupValue.all_objects.filter(organisation=organisation).values_list("domain", "code")
    )
    for domain in DOMAINS.values():
        for value in domain.defaults:
            if (domain.code, value.code) in existing:
                continue
            LookupValue.objects.create(
                organisation=organisation,
                domain=domain.code,
                code=value.code,
                label_fr=value.label_fr,
                label_en=value.label_en,
                system_category=value.system_category,
                color=value.color,
                rank=value.rank,
            )


def _ensure_units(organisation: Organisation) -> None:
    existing = set(
        UnitOfMeasure.all_objects.filter(organisation=organisation).values_list("code", flat=True)
    )
    for code, label, kind in DEFAULT_UNITS:
        if code not in existing:
            UnitOfMeasure.objects.create(
                organisation=organisation, code=code, label=label, quantity_kind=kind
            )


@transaction.atomic
def ensure_reference_data(organisation: Organisation) -> None:
    _ensure_lookups(organisation)
    _ensure_units(organisation)
    _ensure_sequences(organisation)


def ensure_reference_data_on_create(sender, instance, created, raw=False, **kwargs) -> None:
    if created and not raw:
        ensure_reference_data(instance)


def ensure_all_organisations(**kwargs) -> None:
    for organisation in Organisation.objects.all():
        ensure_reference_data(organisation)
