"""Tiers : création (code, import), statut, contact principal."""

from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Company, CompanyContact, CompanyStatus, ObjectType, Organisation
from apps.core.services.numbering import next_code


def _is_import(company: Company, organisation: Organisation) -> bool:
    return str(company.country) != str(organisation.country)


def _free_code(organisation: Organisation) -> str:
    """Prochain code automatique, en sautant ceux déjà saisis à la main."""
    code = next_code(organisation.id, ObjectType.COMPANY)
    while Company.objects.filter(organisation=organisation, code=code).exists():
        code = next_code(organisation.id, ObjectType.COMPANY)
    return code


@transaction.atomic
def create_company(*, organisation: Organisation, data: dict) -> Company:
    data = dict(data)
    if not data.get("code"):
        data["code"] = _free_code(organisation)
    data.setdefault("currency", organisation.currency)
    company = Company(organisation=organisation, **data)
    company.is_import = _is_import(company, organisation)
    company.save()
    return company


@transaction.atomic
def update_company(company: Company, data: dict) -> Company:
    for field, value in data.items():
        setattr(company, field, value)
    company.is_import = _is_import(company, company.organisation)
    company.save()
    return company


@transaction.atomic
def change_status(company: Company, status: str, *, reason: str = "") -> Company:
    if status == CompanyStatus.BLOCKED and not reason.strip():
        raise BusinessRuleError(
            _("Indiquez le motif du blocage."),
            code="reason_required",
            errors={"reason": [_("Indiquez le motif du blocage.")]},
        )
    company.status = status
    company.status_reason = reason.strip() if status == CompanyStatus.BLOCKED else ""
    company.save(update_fields=["status", "status_reason", "updated_at"])
    return company


@transaction.atomic
def save_contact(contact: CompanyContact) -> CompanyContact:
    """Un seul contact principal par tiers : le nouveau remplace l'ancien."""
    if contact.is_primary:
        others = CompanyContact.objects.filter(company_id=contact.company_id, is_primary=True)
        if contact.pk:
            others = others.exclude(pk=contact.pk)
        others.update(is_primary=False)
    contact.save()
    return contact
