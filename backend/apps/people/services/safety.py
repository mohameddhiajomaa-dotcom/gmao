"""EPI, accueils sécurité et intervenants externes (SPEC 9.7, 9.8, règle 14 ; lot 23.1, E78).

Dotation EPI : renouvellement prévu (remise + 12 mois par défaut) ; « Renouveler » clôt la
dotation et en crée une nouvelle. Accueil sécurité : par site, valable jusqu'à une date (fait le
+ 12 mois par défaut). Alertes à 30 jours et le jour même, une fois chacune, à la personne et à
son responsable, par la tâche quotidienne des habilitations."""

from datetime import date, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models import EventType
from apps.core.rbac import has_site_perm
from apps.core.services.notifications import notify
from apps.people.models import (
    ContractType,
    EmployeeStatus,
    ExternalWorkerProfile,
    PpeIssue,
    SafetyInduction,
)
from apps.people.services.certifications import _add_months, _due, _mark, _recipients

DEFAULT_MONTHS = 12
ALERT_DAYS = [30]
PROFILE_FIELDS = (
    "prevention_plan_ref",
    "prevention_plan_valid_until",
    "intervention_start",
    "intervention_end",
    "access_badge",
    "notes",
)


def _stamp(row, actor) -> None:
    if actor is None:
        return
    if row._state.adding:
        row.created_by = actor
    row.updated_by = actor


def _check_write(actor, employee, model: str, action: str) -> None:
    if actor is not None and not has_site_perm(actor, f"people.{action}_{model}", employee.site_id):
        raise PermissionDenied(_("Vous n'avez pas les droits nécessaires pour cette action."))


# EPI


@transaction.atomic
def issue_ppe(
    employee,
    *,
    ppe_type,
    actor,
    size: str = "",
    quantity: int = 1,
    issued_on: date | None = None,
    renewal_due_on: date | None = None,
    notes: str = "",
) -> PpeIssue:
    _check_write(actor, employee, "ppeissue", "add")
    issued_on = issued_on or timezone.localdate()
    errors: dict[str, list[str]] = {}
    if ppe_type.domain != "ppe" or ppe_type.organisation_id != employee.organisation_id:
        errors["ppe_type"] = [_("Choisissez un EPI de la liste « EPI ».")]
    if quantity is None or quantity < 1:
        errors["quantity"] = [_("Quantité d'au moins 1.")]
    due = renewal_due_on or _add_months(issued_on, DEFAULT_MONTHS)
    if due < issued_on:
        errors["renewal_due_on"] = [_("Le renouvellement suit la remise.")]
    if errors:
        raise ValidationError(errors)
    issue = PpeIssue(
        employee=employee,
        ppe_type=ppe_type,
        size=(size or "").strip(),
        quantity=quantity,
        issued_on=issued_on,
        renewal_due_on=due,
        notes=notes or "",
    )
    _stamp(issue, actor)
    issue.save()
    return issue


@transaction.atomic
def update_ppe(issue: PpeIssue, *, actor, **fields) -> PpeIssue:
    _check_write(actor, issue.employee, "ppeissue", "change")
    for field in ("size", "quantity", "issued_on", "renewal_due_on", "notes"):
        if field in fields:
            setattr(issue, field, fields[field])
    if issue.renewal_due_on and issue.renewal_due_on < issue.issued_on:
        raise ValidationError({"renewal_due_on": [_("Le renouvellement suit la remise.")]})
    if "renewal_due_on" in fields:
        issue.alerts_sent = []
    _stamp(issue, actor)
    issue.save()
    return issue


@transaction.atomic
def renew_ppe(
    issue: PpeIssue, *, actor, issued_on: date | None = None, renewal_due_on: date | None = None
) -> PpeIssue:
    """Clôt la dotation (remplacée ce jour) et remet le même EPI (type, taille, quantité)."""
    issue = PpeIssue.objects.select_for_update(of=("self",)).get(pk=issue.pk)
    if issue.returned_on is not None:
        raise BusinessRuleError(
            _("Cette dotation est déjà rendue ou remplacée."), code="already_closed"
        )
    issued_on = issued_on or timezone.localdate()
    fresh = issue_ppe(
        issue.employee,
        ppe_type=issue.ppe_type,
        actor=actor,
        size=issue.size,
        quantity=issue.quantity,
        issued_on=issued_on,
        renewal_due_on=renewal_due_on,
    )
    issue.returned_on = issued_on
    issue.replaced_by = fresh
    _stamp(issue, actor)
    issue.save(update_fields=["returned_on", "replaced_by", "updated_by", "updated_at"])
    return fresh


@transaction.atomic
def return_ppe(issue: PpeIssue, *, actor, returned_on: date | None = None) -> PpeIssue:
    _check_write(actor, issue.employee, "ppeissue", "change")
    if issue.returned_on is not None:
        raise BusinessRuleError(
            _("Cette dotation est déjà rendue ou remplacée."), code="already_closed"
        )
    issue.returned_on = returned_on or timezone.localdate()
    _stamp(issue, actor)
    issue.save(update_fields=["returned_on", "updated_by", "updated_at"])
    return issue


# Accueils sécurité


@transaction.atomic
def save_induction(induction: SafetyInduction, *, actor) -> SafetyInduction:
    _check_write(
        actor, induction.employee, "safetyinduction", "add" if induction._state.adding else "change"
    )
    errors: dict[str, list[str]] = {}
    if induction.site.organisation_id != induction.employee.organisation_id:
        errors["site"] = [_("Site inconnu.")]
    if induction.completed_on is None:
        errors["completed_on"] = [_("Ce champ est obligatoire.")]
    elif induction.valid_until is None:
        induction.valid_until = _add_months(induction.completed_on, DEFAULT_MONTHS)
    if induction.completed_on and induction.valid_until < induction.completed_on:
        errors["valid_until"] = [_("La validité finit après l'accueil.")]
    conductor = induction.conducted_by
    if conductor is not None and conductor.organisation_id != induction.employee.organisation_id:
        errors["conducted_by"] = [_("Personne inconnue.")]
    if errors:
        raise ValidationError(errors)
    if not induction._state.adding:
        induction.alerts_sent = []
    _stamp(induction, actor)
    induction.save()
    return induction


def induction_valid(employee, site_id, on: date) -> bool:
    """Accueil sécurité valide pour `employee` sur le site `site_id` le jour `on`."""
    return SafetyInduction.objects.filter(
        employee=employee, site_id=site_id, completed_on__lte=on, valid_until__gte=on
    ).exists()


# Intervenants externes


@transaction.atomic
def save_external_profile(employee, *, actor, **fields) -> ExternalWorkerProfile:
    unknown = set(fields) - set(PROFILE_FIELDS)
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    if employee.contract_type != ContractType.SUBCONTRACTOR:
        raise ValidationError(
            {"employee": [_("Seul un sous-traitant a un profil d'intervenant externe.")]}
        )
    profile = ExternalWorkerProfile.objects.filter(employee=employee).first()
    _check_write(actor, employee, "externalworkerprofile", "add" if profile is None else "change")
    profile = profile or ExternalWorkerProfile(employee=employee)
    for field, value in fields.items():
        if field in ("prevention_plan_ref", "access_badge", "notes"):
            value = (value or "").strip()
        setattr(profile, field, value)
    if (
        profile.intervention_start
        and profile.intervention_end
        and profile.intervention_end < profile.intervention_start
    ):
        raise ValidationError({"intervention_end": [_("La fin suit le début de l'intervention.")]})
    _stamp(profile, actor)
    profile.save()
    return profile


def external_issues(employee, site_id, on: date) -> list[tuple[str, str]]:
    """Manques d'un intervenant externe à la date `on` sur le site `site_id` : accueil sécurité
    (règle 14, bloquant), période d'intervention et plan de prévention (règle 13)."""
    if employee.contract_type != ContractType.SUBCONTRACTOR:
        return []
    name = employee.full_name
    day = on.strftime("%d/%m/%Y")
    issues: list[tuple[str, str]] = []
    if not induction_valid(employee, site_id, on):
        issues.append(
            (
                "INDUCTION",
                _(
                    "%(name)s : intervenant externe sans accueil sécurité valide sur ce site au "
                    "%(date)s (règle 14)"
                )
                % {"name": name, "date": day},
            )
        )
    profile = ExternalWorkerProfile.objects.filter(employee=employee).first()
    if profile is not None:
        if (profile.intervention_start and on < profile.intervention_start) or (
            profile.intervention_end and on > profile.intervention_end
        ):
            issues.append(
                (
                    "PERIOD",
                    _("%(name)s : hors de sa période d'intervention au %(date)s")
                    % {"name": name, "date": day},
                )
            )
        if profile.prevention_plan_valid_until and on > profile.prevention_plan_valid_until:
            issues.append(
                (
                    "PREVENTION_PLAN",
                    _("%(name)s : plan de prévention %(ref)s expiré au %(date)s")
                    % {"name": name, "ref": profile.prevention_plan_ref or "—", "date": day},
                )
            )
    return issues


# Alertes


def send_alerts(today: date | None = None) -> int:
    """EPI à renouveler et accueils sécurité qui expirent : à 30 jours et le jour même."""
    today = today or timezone.localdate()
    horizon = today + timedelta(days=max(ALERT_DAYS))
    sent = 0
    issues = PpeIssue.objects.filter(
        returned_on__isnull=True,
        renewal_due_on__isnull=False,
        renewal_due_on__lte=horizon,
        renewal_due_on__gte=today - timedelta(days=1),
        employee__status=EmployeeStatus.ACTIVE,
        employee__deleted_at__isnull=True,
    ).select_related("employee__user", "employee__manager__user", "ppe_type")
    for row in issues:
        threshold = _due(row, row.renewal_due_on, ALERT_DAYS, today)
        if threshold is None:
            continue
        with transaction.atomic():
            notify(
                _recipients(row.employee),
                EventType.SAFETY_EXPIRING,
                title=_("%(ppe)s de %(name)s : à renouveler le %(date)s")
                % {
                    "ppe": row.ppe_type.label_fr,
                    "name": row.employee.full_name,
                    "date": row.renewal_due_on.strftime("%d/%m/%Y"),
                },
                link=f"/employees/{row.employee_id}",
            )
            row.alerts_sent = _mark(row.alerts_sent, ALERT_DAYS, threshold)
            row.save(update_fields=["alerts_sent", "updated_at"])
        sent += 1
    inductions = SafetyInduction.objects.filter(
        valid_until__lte=horizon,
        valid_until__gte=today - timedelta(days=1),
        employee__status=EmployeeStatus.ACTIVE,
        employee__deleted_at__isnull=True,
    ).select_related("employee__user", "employee__manager__user", "site")
    for row in inductions:
        # Un accueil plus récent sur le même site remplace celui-ci : pas d'alerte.
        if SafetyInduction.objects.filter(
            employee_id=row.employee_id, site_id=row.site_id, valid_until__gt=row.valid_until
        ).exists():
            continue
        threshold = _due(row, row.valid_until, ALERT_DAYS, today)
        if threshold is None:
            continue
        with transaction.atomic():
            notify(
                _recipients(row.employee),
                EventType.SAFETY_EXPIRING,
                title=_("Accueil sécurité de %(name)s (%(site)s) : expire le %(date)s")
                % {
                    "name": row.employee.full_name,
                    "site": row.site.code,
                    "date": row.valid_until.strftime("%d/%m/%Y"),
                },
                link=f"/employees/{row.employee_id}",
            )
            row.alerts_sent = _mark(row.alerts_sent, ALERT_DAYS, threshold)
            row.save(update_fields=["alerts_sent", "updated_at"])
        sent += 1
    return sent
