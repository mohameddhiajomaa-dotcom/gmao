"""Sécurité de la machine (bloc 3.1, E57) : enregistrée une fois sur la machine, recopiée dans
chaque nouvel OT de la machine ou de ses composants. La copie est figée : modifier la fiche ne
change pas les OT existants."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.work.models import (
    EnergyType,
    LotoPhase,
    LotoStep,
    MachineIsolationPoint,
    MachineSafetyProfile,
    PermitType,
)
from apps.work.selectors import machine_of

EDIT_PERM = "work.change_machinesafetyprofile"


def _check_values(rows, domain: str, organisation_id, field: str, errors: dict) -> None:
    wrong = [row for row in rows if row.domain != domain or row.organisation_id != organisation_id]
    if wrong:
        errors[field] = [_("Valeur hors de la liste attendue.")]


@transaction.atomic
def save_profile(
    asset,
    *,
    user,
    hazards,
    hazard_notes: str,
    ppe,
    certifications,
    requires_permit: bool,
    permit_type: str,
    points: list[dict],
) -> MachineSafetyProfile:
    if asset.node_type != "MACHINE":
        raise ValidationError(
            {"asset": [_("La sécurité se définit sur la machine, pas sur un composant.")]}
        )
    organisation_id = asset.site.organisation_id
    errors: dict[str, list[str]] = {}
    _check_values(hazards, "hazard", organisation_id, "hazard_ids", errors)
    _check_values(ppe, "ppe", organisation_id, "ppe_ids", errors)
    if any(row.organisation_id != organisation_id for row in certifications):
        errors["certification_ids"] = [_("Valeur d'une autre organisation.")]
    if permit_type and permit_type not in PermitType.values:
        errors["permit_type"] = [_("Type de permis inconnu.")]
    for index, point in enumerate(points):
        if not (point.get("isolation_point") or "").strip():
            errors[f"isolation_points.{index}"] = [_("Indiquez le point d'isolement.")]
        if point.get("energy_type", EnergyType.ELECTRICAL) not in EnergyType.values:
            errors[f"isolation_points.{index}"] = [_("Énergie inconnue.")]
        if point.get("safety_point") and _plan_point(point["safety_point"], asset) is None:
            errors[f"isolation_points.{index}"] = [
                _("Le point du plan doit être un sectionneur ou une vanne du site.")
            ]
    if errors:
        raise ValidationError(errors)
    profile, _created = MachineSafetyProfile.objects.get_or_create(
        asset=asset, defaults={"created_by": user, "updated_by": user}
    )
    profile.hazard_notes = (hazard_notes or "").strip()
    profile.requires_permit = bool(requires_permit)
    profile.permit_type = permit_type or ""
    profile.updated_by = user
    profile.save()
    profile.hazards.set(hazards)
    profile.ppe.set(ppe)
    profile.required_certifications.set(certifications)
    profile.isolation_points.all().delete()
    MachineIsolationPoint.objects.bulk_create(
        MachineIsolationPoint(
            profile=profile,
            sequence=index + 1,
            energy_type=point.get("energy_type") or EnergyType.ELECTRICAL,
            isolation_point=point["isolation_point"].strip(),
            instruction=(point.get("instruction") or "").strip(),
            safety_point=_plan_point(point.get("safety_point"), asset),
        )
        for index, point in enumerate(points)
    )
    return profile


def _plan_point(point_id, asset):
    """Sectionneur ou vanne d'un plan du site de la machine (lot 19.1), sinon `None`."""
    from apps.locations.models import ISOLATION_TYPES, SafetyPoint

    if not point_id:
        return None
    return SafetyPoint.objects.filter(
        pk=point_id, floor_plan__site_id=asset.site_id, point_type__in=ISOLATION_TYPES
    ).first()


def profile_for(asset) -> MachineSafetyProfile | None:
    machine = machine_of(asset)
    if machine is None:
        return None
    return MachineSafetyProfile.objects.filter(asset=machine).first()


def apply_to(work_order) -> None:
    """Recopie la sécurité de la machine de la cible dans un OT qui vient d'être créé :
    consignation dans l'ordre des points, déconsignation dans l'ordre inverse."""
    if work_order.asset_id is None:
        return
    profile = profile_for(work_order.asset)
    if profile is None:
        return
    points = list(profile.isolation_points.all())
    work_order.ppe.add(*profile.ppe.all())
    work_order.required_certifications.add(*profile.required_certifications.all())
    steps = [
        LotoStep(
            work_order=work_order,
            phase=phase,
            sequence=index + 1,
            isolation_point=point.isolation_point,
            energy_type=point.energy_type,
            instruction=point.instruction,
            safety_point_id=point.safety_point_id,
        )
        for phase, ordered in ((LotoPhase.LOCK, points), (LotoPhase.UNLOCK, points[::-1]))
        for index, point in enumerate(ordered)
    ]
    LotoStep.objects.bulk_create(steps)
    work_order.requires_loto = work_order.requires_loto or bool(points)
    work_order.requires_permit = work_order.requires_permit or profile.requires_permit
    work_order.safety_from_machine = True
    work_order.save(update_fields=["requires_loto", "requires_permit", "safety_from_machine"])
