"""Données personnelles sensibles (SPEC 9.1, 9.12) : chaque consultation et chaque modification
écrivent une ligne du journal des accès (qui, quand, quels champs, sans les valeurs)."""

from collections.abc import Iterable

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.people.models import AccessAction, EmergencyContact, PersonalDataAccessLog

CONTACT_FIELDS = ("full_name", "relationship", "phone")


def log_access(
    *, viewer, employee, action: str, fields: Iterable[str], remote_addr: str | None = None
) -> PersonalDataAccessLog:
    return PersonalDataAccessLog.objects.create(
        organisation_id=employee.organisation_id,
        viewer=viewer,
        employee=employee,
        action=action,
        fields=list(fields),
        remote_addr=remote_addr or None,
    )


def read_sensitive(employee, *, viewer, remote_addr: str | None = None) -> dict:
    contact = EmergencyContact.objects.filter(employee=employee).first()
    log_access(
        viewer=viewer,
        employee=employee,
        action=AccessAction.VIEW,
        fields=["emergency_contact"],
        remote_addr=remote_addr,
    )
    return {"emergency_contact": contact}


@transaction.atomic
def update_emergency_contact(
    employee,
    *,
    viewer,
    remote_addr: str | None = None,
    full_name: str = "",
    relationship: str | None = None,
    phone: str = "",
) -> EmergencyContact | None:
    """Crée ou met à jour le contact ; les trois champs vides le suppriment. Un lien absent
    (`None`) garde le lien enregistré (audit, défaut 49)."""
    contact = EmergencyContact.objects.select_for_update().filter(employee=employee).first()
    if relationship is None:
        relationship = contact.relationship if contact is not None else ""
    values = {
        "full_name": (full_name or "").strip(),
        "relationship": (relationship or "").strip(),
        "phone": (phone or "").strip(),
    }
    if not any(values.values()):
        if contact is not None:
            contact.delete()
            log_access(
                viewer=viewer,
                employee=employee,
                action=AccessAction.UPDATE,
                fields=["emergency_contact"],
                remote_addr=remote_addr,
            )
        return None
    errors = {
        field: [_("Ce champ est obligatoire.")]
        for field in ("full_name", "phone")
        if not values[field]
    }
    if errors:
        raise ValidationError(errors)
    changed = [
        field
        for field in CONTACT_FIELDS
        if contact is None or getattr(contact, field) != values[field]
    ]
    if contact is None:
        contact = EmergencyContact(employee=employee, created_by=viewer)
    for field, value in values.items():
        setattr(contact, field, value)
    contact.updated_by = viewer
    contact.save()
    if changed:
        log_access(
            viewer=viewer,
            employee=employee,
            action=AccessAction.UPDATE,
            fields=[f"emergency_contact.{field}" for field in changed],
            remote_addr=remote_addr,
        )
    return contact
