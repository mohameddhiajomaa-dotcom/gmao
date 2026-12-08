"""Contrats et garanties (SPEC 11.3) : échéance et alerte, une fois, dans le préavis."""

from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.rbac import users_with_perm
from apps.core.services.notifications import notify
from apps.purchasing.models import Contract


@transaction.atomic
def save_contract(contract: Contract, *, user, assets=None) -> Contract:
    contract.code = (contract.code or "").strip().upper()
    contract.title = (contract.title or "").strip()
    errors: dict[str, list[str]] = {}
    if not contract.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    elif (
        Contract.objects.filter(
            site__organisation_id=contract.site.organisation_id, code__iexact=contract.code
        )
        .exclude(pk=contract.pk)
        .exists()
    ):
        errors["code"] = [_("Cette référence existe déjà.")]
    if contract.company.organisation_id != contract.site.organisation_id:
        errors["company"] = [_("Tiers inconnu.")]
    if contract.ends_on and contract.starts_on and contract.ends_on < contract.starts_on:
        errors["ends_on"] = [_("L'échéance précède le début.")]
    if assets is not None and any(asset.site_id != contract.site_id for asset in assets):
        errors["assets"] = [_("Les machines doivent être sur le site du contrat.")]
    if errors:
        raise ValidationError(errors)
    if not contract._state.adding:
        previous = Contract.objects.filter(pk=contract.pk).values_list("ends_on", flat=True).first()
        if previous != contract.ends_on:
            contract.alerted_on = None  # nouvelle échéance : nouvelle alerte
    if user is not None:
        if contract._state.adding:
            contract.created_by = user
        contract.updated_by = user
    contract.save()
    if assets is not None:
        contract.assets.set(assets)
    return contract


def expiring(organisation, within_days: int, *, today: date | None = None):
    today = today or timezone.localdate()
    return Contract.objects.filter(
        site__organisation=organisation,
        ends_on__gte=today,
        ends_on__lte=today + timedelta(days=within_days),
    ).order_by("ends_on", "code")


def alert_expiring(today: date | None = None) -> int:
    """Notifie une fois (par échéance) les acheteurs et les responsables du site des contrats
    entrés dans leur préavis. Renvoie le nombre de contrats signalés."""
    today = today or timezone.localdate()
    due = Contract.objects.filter(ends_on__gte=today, alerted_on__isnull=True).select_related(
        "site", "company"
    )
    count = 0
    for contract in due:
        if contract.ends_on > today + timedelta(days=contract.notice_days):
            continue
        organisation_id = contract.site.organisation_id
        recipients = set(
            users_with_perm("purchasing.change_contract", contract.site_id, organisation_id)
        ) | set(users_with_perm("work.approve_workorder", contract.site_id, organisation_id))
        notify(
            recipients,
            "CONTRACT_EXPIRING",
            title=_("Contrat %(code)s : échéance le %(date)s")
            % {"code": contract.code, "date": contract.ends_on.strftime("%d/%m/%Y")},
            body=f"{contract.company.name} · {contract.title}",
            link="/purchasing/contracts",
        )
        Contract.objects.filter(pk=contract.pk).update(alerted_on=today)
        count += 1
    return count
