"""Coûts horaires envoyés par l'ERP (lot 24.3, E79) : coûts standard par métier et catégorie,
taux individuels (personne retrouvée par sa référence externe, à défaut son matricule).

Tout ou rien : une ligne en erreur refuse l'envoi entier. Idempotent : même taux à la même date =
inchangé ; même date, autre montant = mis à jour ; nouvelle date = ajout (ferme la période
ouverte, par les services du lot 5.2, source ERP)."""

from collections import Counter
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.people.models import (
    Employee,
    EmployeeCategory,
    EmployeeRate,
    LaborRate,
    RateSource,
    Trade,
)
from apps.people.services import rates


def _messages(error: ValidationError) -> list[str]:
    if hasattr(error, "message_dict"):
        return [message for messages in error.message_dict.values() for message in messages]
    return list(error.messages)


def _upsert(existing, cost: Decimal, external_ref: str, add, counts: Counter) -> None:
    if existing is None:
        add()
        counts["created"] += 1
    elif existing.hourly_cost == cost and existing.source == RateSource.ERP:
        counts["unchanged"] += 1
    else:
        changes = {"hourly_cost": cost, "source": RateSource.ERP}
        if external_ref:
            changes["external_ref"] = external_ref
        update = (
            rates.update_labor_rate
            if isinstance(existing, LaborRate)
            else (rates.update_employee_rate)
        )
        update(existing, **changes)
        counts["updated"] += 1


def _employee(organisation, reference: str) -> Employee | None:
    rows = Employee.objects.filter(organisation=organisation, anonymized_at__isnull=True)
    return (
        rows.filter(external_ref=reference).exclude(external_ref="").first()
        or rows.filter(employee_number__iexact=reference).first()
    )


@transaction.atomic
def apply_rates(organisation, *, labor_rates=(), employee_rates=()) -> dict:
    counts: Counter = Counter()
    errors: dict[str, list[str]] = {}
    for index, row in enumerate(labor_rates):
        key = f"labor_rates[{index}]"
        trade = Trade.objects.filter(organisation=organisation, code__iexact=row["trade"]).first()
        if trade is None:
            errors[key] = [_("Métier inconnu : %s.") % row["trade"]]
            continue
        if row["category"] not in EmployeeCategory.values:
            errors[key] = [_("Catégorie inconnue : %s.") % row["category"]]
            continue
        existing = LaborRate.objects.filter(
            organisation=organisation,
            trade=trade,
            category=row["category"],
            valid_from=row["valid_from"],
        ).first()
        try:
            _upsert(
                existing,
                row["hourly_cost"],
                row.get("external_ref", ""),
                lambda row=row, trade=trade: rates.add_labor_rate(
                    organisation=organisation,
                    trade=trade,
                    category=row["category"],
                    hourly_cost=row["hourly_cost"],
                    valid_from=row["valid_from"],
                    source=RateSource.ERP,
                    external_ref=row.get("external_ref", ""),
                ),
                counts,
            )
        except ValidationError as error:
            errors[key] = _messages(error)
    for index, row in enumerate(employee_rates):
        key = f"employee_rates[{index}]"
        person = _employee(organisation, row["employee"])
        if person is None:
            errors[key] = [_("Personne inconnue : %s.") % row["employee"]]
            continue
        existing = EmployeeRate.objects.filter(
            employee=person, valid_from=row["valid_from"]
        ).first()
        try:
            _upsert(
                existing,
                row["hourly_cost"],
                row.get("external_ref", ""),
                lambda row=row, person=person: rates.add_employee_rate(
                    person,
                    hourly_cost=row["hourly_cost"],
                    valid_from=row["valid_from"],
                    source=RateSource.ERP,
                    external_ref=row.get("external_ref", ""),
                ),
                counts,
            )
        except ValidationError as error:
            errors[key] = _messages(error)
    if errors:
        raise ValidationError(errors)
    return {key: counts[key] for key in ("created", "updated", "unchanged")}
