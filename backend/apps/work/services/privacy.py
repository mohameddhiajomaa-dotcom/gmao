"""Données personnelles d'une personne (lot 24.3, SPEC 9.12, règle 17, E79).

Export JSON (portabilité) et anonymisation irréversible, réservés aux RH et à l'administrateur
(`people.export_employee_data`, `people.anonymize_employee`), journalisés dans le journal d'accès
aux données personnelles. Placé dans `work` : il lit et réécrit aussi les pointages, feuilles et
OT (« signé par »), et `people` ne dépend pas de `work`.

Anonymisation : l'historique technique (pointages, affectations, compétences, habilitations,
formations) est gardé mais devient pseudonyme ; les textes libres (commentaires d'OT, comptes
rendus) ne sont pas réécrits."""

import json
import re
from datetime import date, datetime
from decimal import Decimal

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models import AuditLogEntry, Comment, Document, Notification
from apps.core.rbac import has_site_perm
from apps.people.models import (
    Absence,
    AccessAction,
    Certification,
    EmergencyContact,
    Employee,
    EmployeeRate,
    EmployeeSkill,
    EmployeeStatus,
    ExternalWorkerProfile,
    MedicalFitness,
    PpeIssue,
    SafetyInduction,
    Team,
    TrainingParticipation,
)
from apps.people.services.sensitive import log_access
from apps.work.models import TimeEntry, Timesheet, WorkOrder, WorkOrderAssignment

EXPORT = "people.export_employee_data"
ANONYMIZE = "people.anonymize_employee"


def _check(actor, perm: str, employee: Employee) -> None:
    if actor is not None and not has_site_perm(actor, perm, employee.site_id):
        raise PermissionDenied(_("Vous n'avez pas les droits nécessaires pour cette action."))


def _plain(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    return value


def _rows(queryset, fields: tuple[str, ...]) -> list[dict]:
    return [{key: _plain(value) for key, value in row.items()} for row in queryset.values(*fields)]


def export(employee: Employee, *, viewer, remote_addr: str | None = None) -> dict:
    """Toutes les données de la personne, sensibles comprises ; aucun coût d'OT."""
    _check(viewer, EXPORT, employee)
    contact = EmergencyContact.objects.filter(employee=employee).first()
    fitness = MedicalFitness.objects.filter(employee=employee).first()
    profile = ExternalWorkerProfile.objects.filter(employee=employee).first()
    data = {
        "generated_at": timezone.now().isoformat(),
        "employee": {
            "employee_number": employee.employee_number,
            "first_name": employee.first_name,
            "last_name": employee.last_name,
            "site": employee.site.code,
            "job_title": employee.job_title.name if employee.job_title_id else None,
            "department": employee.department.name if employee.department_id else None,
            "team": employee.team.name if employee.team_id else None,
            "manager": employee.manager.full_name if employee.manager_id else None,
            "hire_date": _plain(employee.hire_date),
            "contract_type": employee.contract_type,
            "category": employee.category,
            "status": employee.status,
            "work_phone": employee.work_phone,
            "work_email": employee.work_email,
            "external_ref": employee.external_ref,
            "employer_company": employee.employer_company.name
            if employee.employer_company_id
            else None,
            "account": employee.user.email if employee.user_id else None,
        },
        "emergency_contact": None
        if contact is None
        else {
            "full_name": contact.full_name,
            "relationship": contact.relationship,
            "phone": contact.phone,
        },
        "medical_fitness": None
        if fitness is None
        else {"status": fitness.status, "valid_until": _plain(fitness.valid_until)},
        "individual_rates": _rows(
            EmployeeRate.objects.filter(employee=employee).order_by("valid_from"),
            ("hourly_cost", "valid_from", "valid_to", "source"),
        ),
        "skills": _rows(
            EmployeeSkill.objects.filter(employee=employee).order_by("skill__name"),
            ("skill__name", "level", "assessed_on"),
        ),
        "certifications": _rows(
            Certification.objects.filter(employee=employee).order_by("obtained_on"),
            ("certification_type__code", "number", "obtained_on", "expires_on", "issuing_body"),
        ),
        "trainings": _rows(
            TrainingParticipation.objects.filter(employee=employee).order_by("training__starts_on"),
            ("training__title", "training__starts_on", "training__duration_hours", "result"),
        ),
        "ppe": _rows(
            PpeIssue.objects.filter(employee=employee).order_by("issued_on"),
            ("ppe_type__code", "size", "quantity", "issued_on", "renewal_due_on", "returned_on"),
        ),
        "safety_inductions": _rows(
            SafetyInduction.objects.filter(employee=employee).order_by("completed_on"),
            ("site__code", "completed_on", "valid_until"),
        ),
        "external_profile": None
        if profile is None
        else {
            "prevention_plan_ref": profile.prevention_plan_ref,
            "prevention_plan_valid_until": _plain(profile.prevention_plan_valid_until),
            "intervention_start": _plain(profile.intervention_start),
            "intervention_end": _plain(profile.intervention_end),
            "access_badge": profile.access_badge,
        },
        "absences": _rows(
            Absence.all_objects.filter(employee=employee).order_by("starts_at"),
            ("absence_type", "starts_at", "ends_at"),
        ),
        "time_entries": _rows(
            TimeEntry.objects.filter(employee=employee).order_by("started_at"),
            ("work_order__code", "started_at", "hours"),
        ),
        "timesheets": _rows(
            Timesheet.objects.filter(employee=employee).order_by("week_start"),
            ("week_start", "status", "total_hours", "overtime_hours"),
        ),
    }
    data["time_entries"] = [
        {
            "work_order": row["work_order__code"],
            "started_at": row["started_at"],
            "hours": row["hours"],
        }
        for row in data["time_entries"]
    ]
    log_access(
        viewer=viewer,
        employee=employee,
        action=AccessAction.EXPORT,
        fields=[key for key in data if key != "generated_at"],
        remote_addr=remote_addr,
    )
    return data


def _short(employee: Employee) -> str:
    return str(employee.pk).replace("-", "")[-6:].upper()


def _replace(text: str, swaps) -> str:
    for old, new in swaps:
        if old == swaps[-1][0]:  # matricule : mot entier seulement
            text = re.sub(rf"(?<![\w-]){re.escape(old)}(?![\w-])", new, text)
        else:
            text = text.replace(old, new)
    return text


def _scrub(entries, swaps, organisation_id) -> None:
    """Remplace sur place, dans le journal d'audit et les notifications de l'organisation."""
    tokens = [old for old, _new in swaps]
    matching = Q()
    for token in tokens:
        matching |= Q(object_repr__contains=token) | Q(changes__icontains=token)
    for entry in entries.filter(matching).only("pk", "object_repr", "changes"):
        changes = json.loads(_replace(json.dumps(entry.changes, ensure_ascii=False), swaps))
        AuditLogEntry.objects.filter(pk=entry.pk).update(
            object_repr=_replace(entry.object_repr, swaps)[:200], changes=changes
        )
    matching = Q()
    for token in tokens:
        matching |= Q(title__contains=token) | Q(body__contains=token)
    rows = Notification.objects.filter(recipient__organisation_id=organisation_id).filter(matching)
    for row in rows.only("pk", "title", "body"):
        Notification.objects.filter(pk=row.pk).update(
            title=_replace(row.title, swaps)[:200], body=_replace(row.body, swaps)
        )


@transaction.atomic
def anonymize(
    employee: Employee, *, actor, confirmation: str, remote_addr: str | None = None
) -> Employee:
    """Anonymise une personne inactive, sans affectation à venir ni chronomètre, chef d'aucune
    équipe ; `confirmation` doit reprendre son matricule. Irréversible."""
    _check(actor, ANONYMIZE, employee)
    employee = Employee.objects.select_for_update().get(pk=employee.pk)
    if employee.anonymized_at is not None:
        raise BusinessRuleError(_("Cette personne est déjà anonymisée."), code="already_anonymized")
    if employee.status != EmployeeStatus.INACTIVE:
        raise BusinessRuleError(
            _("Désactivez d'abord la personne (règle 17)."), code="still_active"
        )
    if (confirmation or "").strip().upper() != employee.employee_number.upper():
        raise ValidationError({"confirmation": [_("Retapez le matricule exact de la personne.")]})
    now = timezone.now()
    if WorkOrderAssignment.objects.filter(employee=employee, scheduled_start__gte=now).exists():
        raise BusinessRuleError(
            _("Des affectations à venir restent à réaffecter."), code="future_assignments"
        )
    if TimeEntry.objects.filter(employee=employee, ended_at__isnull=True).exists():
        raise BusinessRuleError(_("Un chronomètre est en cours."), code="timer_running")
    if Team.objects.filter(leader=employee).exists():
        raise BusinessRuleError(_("Cette personne dirige encore une équipe."), code="team_leader")
    old_name = employee.full_name
    old_number = employee.employee_number
    short = _short(employee)
    log_access(
        viewer=actor,
        employee=employee,
        action=AccessAction.ANONYMIZE,
        fields=["identity", "account", "sensitive", "documents", "comments"],
        remote_addr=remote_addr,
    )
    # Compte lié : désactivé et vidé.
    account = employee.user
    old_emails = [(employee.work_email, "[effacé]")]
    if account is not None:
        new_email = f"anonyme-{short.lower()}-{account.pk.hex[:8]}@invalid"
        old_emails.append((account.email, new_email))
        account.is_active = False
        account.email = new_email
        account.first_name = ""
        account.last_name = ""
        account.set_unusable_password()
        account.save()
    # Fiche.
    employee.first_name = "Anonyme"
    employee.last_name = short
    employee.employee_number = f"ANON-{short}"
    employee.work_phone = ""
    employee.work_email = ""
    employee.hire_date = None
    employee.external_ref = ""
    employee.manager = None
    employee.user = None
    employee.anonymized_at = now
    if actor is not None:
        employee.updated_by = actor
    employee.save()
    # Données sensibles et pièces de la fiche.
    EmergencyContact.objects.filter(employee=employee).delete()
    MedicalFitness.objects.filter(employee=employee).delete()
    EmployeeRate.objects.filter(employee=employee).delete()
    employee_type = ContentType.objects.get_for_model(Employee)
    for document in Document.all_objects.filter(content_type=employee_type, object_id=employee.pk):
        document.file.delete(save=False)
        document.hard_delete()
    Comment.all_objects.filter(content_type=employee_type, object_id=employee.pk).hard_delete()
    PpeIssue.objects.filter(employee=employee).update(size="", notes="")
    SafetyInduction.objects.filter(employee=employee).update(notes="")
    ExternalWorkerProfile.objects.filter(employee=employee).update(access_badge="", notes="")
    Certification.objects.filter(employee=employee).update(number="")
    Absence.all_objects.filter(employee=employee).update(comment="")
    WorkOrder.objects.filter(signed_by_name=old_name).update(signed_by_name=employee.full_name)
    # Journal d'audit : les anciennes valeurs de la fiche et de ses habilitations (numéros) sont
    # effacées ; ailleurs (libellés et modifications d'autres objets, notifications), le nom, le
    # matricule et les e-mails sont remplacés sur place, le reste de l'historique est gardé.
    entries = AuditLogEntry.objects.filter(organisation_id=employee.organisation_id)
    entries.filter(content_type=employee_type, object_pk=str(employee.pk)).update(
        changes={}, object_repr=str(employee)
    )
    certification_type = ContentType.objects.get_for_model(Certification)
    certificates = Certification.objects.filter(employee=employee).values_list("pk", flat=True)
    entries.filter(
        content_type=certification_type, object_pk__in=[str(pk) for pk in certificates]
    ).update(changes={})
    swaps = [
        (f"{old_number} — {old_name}", str(employee)),
        (old_name, employee.full_name),
        *((value, new) for value, new in old_emails if value),
        (old_number, employee.employee_number),
    ]
    _scrub(entries, swaps, employee.organisation_id)
    if account is not None:
        Notification.objects.filter(recipient=account).delete()
    return employee
