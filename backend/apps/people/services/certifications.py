"""Habilitations, aptitude médicale et alertes d'expiration (lot 14.2, SPEC 9.5)."""

from calendar import monthrange
from datetime import date, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.models import EventType
from apps.core.rbac import has_site_perm
from apps.core.services.notifications import notify
from apps.people.models import (
    AccessAction,
    Certification,
    CertificationCategory,
    CertificationType,
    EmployeeStatus,
    FitnessStatus,
    MedicalFitness,
)
from apps.people.services.sensitive import log_access

C = CertificationCategory
# Jeu de base (SPEC 9.5) : (code, nom, catégorie, référence, validité en mois).
DEFAULT_TYPES = (
    ("B0", "Non-électricien, travaux hors tension", C.ELECTRICAL, "NF C 18-510", 36),
    ("H0", "Non-électricien, haute tension", C.ELECTRICAL, "NF C 18-510", 36),
    ("B1V", "Exécutant électricien basse tension, voisinage", C.ELECTRICAL, "NF C 18-510", 36),
    ("B2V", "Chargé de travaux basse tension, voisinage", C.ELECTRICAL, "NF C 18-510", 36),
    ("BR", "Chargé d'intervention basse tension", C.ELECTRICAL, "NF C 18-510", 36),
    ("BC", "Chargé de consignation basse tension", C.ELECTRICAL, "NF C 18-510", 36),
    ("CACES-R489", "CACES R489 chariots élévateurs", C.VEHICLE, "R489", 60),
    ("HAUTEUR", "Travail en hauteur et port du harnais", C.HEIGHT, "", 36),
    ("ATEX", "Intervention en zone ATEX niveau 1", C.ATEX, "ISM-ATEX", 36),
    ("SST", "Sauveteur secouriste du travail", C.FIRST_AID, "", 24),
    ("PERMIS-FEU", "Permis de feu", C.HOT_WORK, "", 12),
)


def _stamp(row, actor) -> None:
    if actor is not None:
        row.updated_by = actor
        if row._state.adding:
            row.created_by = actor


def _add_months(day: date, months: int) -> date:
    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


@transaction.atomic
def save_type(cert_type: CertificationType, *, actor=None) -> CertificationType:
    errors: dict[str, list[str]] = {}
    cert_type.code = (cert_type.code or "").strip().upper()
    cert_type.name = (cert_type.name or "").strip()
    if not cert_type.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    duplicate = CertificationType.objects.filter(
        organisation_id=cert_type.organisation_id, code__iexact=cert_type.code
    )
    if not cert_type._state.adding:
        duplicate = duplicate.exclude(pk=cert_type.pk)
    if cert_type.code and duplicate.exists():
        errors["code"] = [_("Ce code existe déjà.")]
    days = cert_type.alert_days or []
    if not isinstance(days, list) or not all(isinstance(d, int) and 0 < d <= 365 for d in days):
        errors["alert_days"] = [_("Indiquez des nombres de jours entre 1 et 365.")]
    if errors:
        raise ValidationError(errors)
    cert_type.alert_days = sorted(set(days), reverse=True)
    _stamp(cert_type, actor)
    cert_type.save()
    return cert_type


@transaction.atomic
def default_types(organisation, *, actor=None) -> list[CertificationType]:
    """Crée les types de base absents (idempotent)."""
    rows = []
    for code, name, category, reference, months in DEFAULT_TYPES:
        row = CertificationType.objects.filter(organisation=organisation, code=code).first()
        if row is None:
            row = save_type(
                CertificationType(
                    organisation=organisation,
                    code=code,
                    name=name,
                    category=category,
                    standard_ref=reference,
                    validity_months=months,
                ),
                actor=actor,
            )
        rows.append(row)
    return rows


def _check_write(actor, employee, action: str) -> None:
    if actor is not None and not has_site_perm(
        actor, f"people.{action}_certification", employee.site_id
    ):
        raise PermissionDenied(_("Vous n'avez pas les droits nécessaires pour cette action."))


@transaction.atomic
def save_certification(certification: Certification, *, actor=None) -> Certification:
    adding = certification._state.adding
    _check_write(actor, certification.employee, "add" if adding else "change")
    errors: dict[str, list[str]] = {}
    cert_type = certification.certification_type
    if cert_type.organisation_id != certification.employee.organisation_id:
        errors["certification_type"] = [_("Type inconnu.")]
    if certification.obtained_on is None:
        errors["obtained_on"] = [_("Ce champ est obligatoire.")]
    elif certification.expires_on is None and cert_type.validity_months:
        certification.expires_on = _add_months(certification.obtained_on, cert_type.validity_months)
    if (
        certification.obtained_on
        and certification.expires_on
        and certification.expires_on < certification.obtained_on
    ):
        errors["expires_on"] = [_("L'expiration précède l'obtention.")]
    if errors:
        raise ValidationError(errors)
    if not adding:
        previous = Certification.objects.filter(pk=certification.pk).values_list(
            "expires_on", flat=True
        )
        if previous.first() != certification.expires_on:
            certification.alerts_sent = []
    certification.number = (certification.number or "").strip()
    certification.issuing_body = (certification.issuing_body or "").strip()
    _stamp(certification, actor)
    certification.save()
    return certification


@transaction.atomic
def delete_certification(certification: Certification, *, actor=None) -> None:
    _check_write(actor, certification.employee, "delete")
    certification.delete(user=actor)


def valid_on(employee, cert_type, on: date) -> bool:
    return Certification.objects.filter(
        Q(expires_on__isnull=True) | Q(expires_on__gte=on),
        employee=employee,
        certification_type=cert_type,
        obtained_on__lte=on,
    ).exists()


def read_fitness(employee, *, viewer, remote_addr: str | None = None) -> dict:
    row = MedicalFitness.objects.filter(employee=employee).first()
    log_access(
        viewer=viewer,
        employee=employee,
        action=AccessAction.VIEW,
        fields=["medical_fitness"],
        remote_addr=remote_addr,
    )
    return {
        "status": row.status if row else None,
        "valid_until": row.valid_until if row else None,
    }


@transaction.atomic
def set_fitness(
    employee, *, status, valid_until, viewer, remote_addr: str | None = None
) -> MedicalFitness | None:
    """Statut et validité ; un statut vide supprime l'aptitude enregistrée."""
    log_access(
        viewer=viewer,
        employee=employee,
        action=AccessAction.UPDATE,
        fields=["medical_fitness"],
        remote_addr=remote_addr,
    )
    if not status:
        MedicalFitness.objects.filter(employee=employee).delete()
        return None
    if status not in FitnessStatus.values:
        raise ValidationError({"status": [_("Statut inconnu.")]})
    row = MedicalFitness.objects.filter(employee=employee).first() or MedicalFitness(
        employee=employee
    )
    if row.valid_until != valid_until:
        row.alerts_sent = []
    row.status = status
    row.valid_until = valid_until
    _stamp(row, viewer)
    row.save()
    return row


def _recipients(employee) -> list:
    users = []
    if employee.user_id and employee.user.is_active:
        users.append(employee.user)
    manager = employee.manager
    if manager is not None and manager.user_id and manager.user.is_active:
        users.append(manager.user)
    return users


def _due(row, expires: date, days: list[int], today: date) -> int | None:
    """Seuil à notifier aujourd'hui (le plus petit atteint et pas encore envoyé), ou None."""
    remaining = (expires - today).days
    thresholds = sorted(set(days) | {0})
    for threshold in thresholds:
        if remaining <= threshold and threshold not in (row.alerts_sent or []):
            return threshold
    return None


def _mark(sent, days, threshold: int) -> list[int]:
    """Le seuil notifié et les seuils plus lointains sont considérés comme envoyés."""
    return sorted(set(sent or []) | {d for d in set(days or []) | {0} if d >= threshold})


def send_alerts(today: date | None = None) -> int:
    """Alertes 60 et 30 jours (et le jour même) à la personne et à son responsable (SPEC 9.5)."""
    today = today or timezone.localdate()
    horizon = today + timedelta(days=366)
    sent = 0
    rows = Certification.objects.filter(
        expires_on__isnull=False,
        expires_on__lte=horizon,
        expires_on__gte=today - timedelta(days=1),
        employee__status=EmployeeStatus.ACTIVE,
        employee__deleted_at__isnull=True,
    ).select_related("employee__user", "employee__manager__user", "certification_type")
    for row in rows:
        threshold = _due(row, row.expires_on, row.certification_type.alert_days or [], today)
        if threshold is None:
            continue
        with transaction.atomic():
            notify(
                _recipients(row.employee),
                EventType.CERT_EXPIRING,
                title=_("%(code)s de %(name)s : expire le %(date)s")
                % {
                    "code": row.certification_type.code,
                    "name": row.employee.full_name,
                    "date": row.expires_on.strftime("%d/%m/%Y"),
                },
                link=f"/employees/{row.employee_id}",
            )
            row.alerts_sent = _mark(row.alerts_sent, row.certification_type.alert_days, threshold)
            row.save(update_fields=["alerts_sent", "updated_at"])
        sent += 1
    fitness_rows = MedicalFitness.objects.filter(
        valid_until__isnull=False,
        valid_until__lte=today + timedelta(days=60),
        valid_until__gte=today - timedelta(days=1),
        employee__status=EmployeeStatus.ACTIVE,
    ).select_related("employee__user", "employee__manager__user")
    for row in fitness_rows:
        threshold = _due(row, row.valid_until, [60, 30], today)
        if threshold is None:
            continue
        with transaction.atomic():
            notify(
                _recipients(row.employee),
                EventType.CERT_EXPIRING,
                title=_("Aptitude médicale de %(name)s : à renouveler avant le %(date)s")
                % {"name": row.employee.full_name, "date": row.valid_until.strftime("%d/%m/%Y")},
                link=f"/employees/{row.employee_id}",
            )
            row.alerts_sent = _mark(row.alerts_sent, [60, 30], threshold)
            row.save(update_fields=["alerts_sent", "updated_at"])
        sent += 1
    return sent
