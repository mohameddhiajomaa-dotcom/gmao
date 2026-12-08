"""Incidents et presque-accidents (SPEC 9.7, lot 23.2, E78) : déclaration (depuis un OT ou hors
OT), analyse (causes et actions correctives exigées), clôture, réouverture."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models.numbering import ObjectType
from apps.core.services.numbering import next_code
from apps.work.models import IncidentSeverity, IncidentStatus, IncidentType, SafetyIncident

S = IncidentStatus


@transaction.atomic
def declare(
    *,
    user,
    incident_type: str,
    severity: str,
    occurred_at,
    description: str,
    site=None,
    work_order=None,
    asset=None,
    immediate_actions: str = "",
    involved=(),
) -> SafetyIncident:
    errors: dict[str, list[str]] = {}
    if work_order is not None:
        site = work_order.site
        asset = asset or work_order.asset
    if site is None:
        errors["site"] = [_("Indiquez le site (ou l'OT) de l'incident.")]
    elif site.organisation_id != user.organisation_id and not user.is_superuser:
        errors["site"] = [_("Site inconnu.")]
    if asset is not None and site is not None and asset.site_id != site.pk:
        errors["asset"] = [_("L'équipement doit être sur le site de l'incident.")]
    if incident_type not in IncidentType.values:
        errors["incident_type"] = [_("Type inconnu.")]
    if severity not in IncidentSeverity.values:
        errors["severity"] = [_("Gravité inconnue.")]
    if not (description or "").strip():
        errors["description"] = [_("Décrivez ce qui s'est passé (sans donnée médicale).")]
    if occurred_at is None:
        errors["occurred_at"] = [_("Ce champ est obligatoire.")]
    elif occurred_at > timezone.now():
        errors["occurred_at"] = [_("L'incident ne peut pas être dans le futur.")]
    people = list(involved or [])
    if site is not None and any(person.site_id != site.pk for person in people):
        errors["involved"] = [_("Les personnes concernées sont du site de l'incident.")]
    if errors:
        raise ValidationError(errors)
    incident = SafetyIncident.objects.create(
        organisation_id=site.organisation_id,
        site=site,
        code=next_code(site.organisation_id, ObjectType.INCIDENT, site=site),
        work_order=work_order,
        asset=asset,
        incident_type=incident_type,
        severity=severity,
        occurred_at=occurred_at,
        declared_by=user,
        description=description.strip(),
        immediate_actions=(immediate_actions or "").strip(),
        created_by=user,
        updated_by=user,
    )
    incident.involved.set(people)
    return incident


@transaction.atomic
def update(incident: SafetyIncident, *, user, **fields) -> SafetyIncident:
    """Description, mesures immédiates, gravité et personnes concernées tant qu'il est ouvert."""
    if incident.status != S.OPEN:
        raise BusinessRuleError(_("Seul un incident ouvert se modifie."), code="not_open")
    people = fields.pop("involved", None)
    for field in ("description", "immediate_actions", "severity", "incident_type"):
        if field in fields:
            setattr(incident, field, fields[field])
    if people is not None:
        if any(person.site_id != incident.site_id for person in people):
            raise ValidationError(
                {"involved": [_("Les personnes concernées sont du site de l'incident.")]}
            )
        incident.involved.set(people)
    incident.updated_by = user
    incident.save()
    return incident


@transaction.atomic
def analyse(incident: SafetyIncident, *, user, causes: str, corrective_actions: str):
    if incident.status == S.CLOSED:
        raise BusinessRuleError(_("Cet incident est clos."), code="closed")
    errors: dict[str, list[str]] = {}
    if not (causes or "").strip():
        errors["causes"] = [_("Indiquez les causes.")]
    if not (corrective_actions or "").strip():
        errors["corrective_actions"] = [_("Indiquez les actions correctives.")]
    if errors:
        raise ValidationError(errors)
    incident.causes = causes.strip()
    incident.corrective_actions = corrective_actions.strip()
    incident.status = S.ANALYSED
    incident.analysed_at = timezone.now()
    incident.analysed_by = user
    incident.updated_by = user
    incident.save()
    return incident


@transaction.atomic
def close(incident: SafetyIncident, *, user) -> SafetyIncident:
    if incident.status != S.ANALYSED:
        raise BusinessRuleError(
            _("Analysez l'incident (causes et actions correctives) avant de le clore."),
            code="not_analysed",
        )
    incident.status = S.CLOSED
    incident.closed_at = timezone.now()
    incident.closed_by = user
    incident.updated_by = user
    incident.save()
    return incident


@transaction.atomic
def reopen(incident: SafetyIncident, *, user) -> SafetyIncident:
    if incident.status != S.CLOSED:
        raise BusinessRuleError(_("Seul un incident clos se rouvre."), code="not_closed")
    incident.status = S.ANALYSED
    incident.closed_at = None
    incident.closed_by = None
    incident.updated_by = user
    incident.save()
    return incident
