"""Widgets de la phase 3 (lot 26.4, E81) : incidents et presque-accidents à traiter (lot 23.2),
actions préconisées des AMDEC (lot 22.1).

Importé en fin de `widgets` (utilise ses aides)."""

from django.db.models import Case, F, IntegerField, Q, Value, When
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.analytics import widgets as base
from apps.analytics.widgets_supply import _item, _moment

VIEW_INCIDENT = "work.view_safetyincident"
VIEW_FMEA = "reliability.view_fmea"
SEVERITY_COLORS = {"HIGH": "#dc2626", "MEDIUM": "#d97706", "LOW": ""}


def _short(text: str, size: int = 90) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= size else f"{text[: size - 1]}…"


def open_incidents(user, filters) -> dict:
    """Incidents et presque-accidents ouverts ou analysés (à clore), les plus graves d'abord."""
    from apps.work.models import IncidentStatus, SafetyIncident

    rows = (
        SafetyIncident.objects.filter(
            site_id__in=base._site_ids(user, VIEW_INCIDENT, filters),
            status__in=[IncidentStatus.OPEN, IncidentStatus.ANALYSED],
        )
        .select_related("asset")
        .annotate(
            rank=Case(
                When(severity="HIGH", then=Value(0)),
                When(severity="MEDIUM", then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        )
        .order_by("rank", "-occurred_at")
    )
    items = []
    for incident in rows[: base.LIMIT]:
        detail = f"{incident.get_incident_type_display()} · {incident.get_severity_display()}"
        if incident.asset_id:
            detail = f"{detail} · {incident.asset.code}"
        item = _item(
            incident.pk,
            "incident",
            incident.code,
            _short(incident.description),
            detail,
            state=incident.status,
            color=SEVERITY_COLORS.get(incident.severity, ""),
            date=incident.occurred_at,
        )
        item["state_label"] = incident.get_status_display()
        items.append(item)
    values = [
        base._value("open", _("Ouverts"), rows.filter(status=IncidentStatus.OPEN).count()),
        base._value(
            "analysed", _("Analysés, à clore"), rows.filter(status=IncidentStatus.ANALYSED).count()
        ),
        base._value("high", _("Gravité élevée"), rows.filter(severity="HIGH").count()),
    ]
    return base._result("open_incidents", rows.count(), items, values)


def fmea_actions(user, filters) -> dict:
    """Actions préconisées des AMDEC non faites (brouillons et validées), en retard d'abord ;
    les AMDEC génériques d'un type (sans site) comptent pour tous les sites."""
    from apps.reliability.models import ActionStatus, FmeaLine, FmeaStatus

    today = timezone.localdate()
    site_ids = base._site_ids(user, VIEW_FMEA, filters)
    rows = (
        FmeaLine.objects.filter(
            fmea__organisation_id=user.organisation_id,
            fmea__deleted_at__isnull=True,
            fmea__status__in=[FmeaStatus.DRAFT, FmeaStatus.VALIDATED],
        )
        .filter(Q(fmea__site_id__in=site_ids) | Q(fmea__site__isnull=True))
        .exclude(recommended_action="")
        .exclude(action_status=ActionStatus.DONE)
        .select_related("fmea", "action_owner")
        .annotate(
            late=Case(
                When(action_due_on__lt=today, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by(
            "late", F("action_due_on").asc(nulls_last=True), F("criticality").desc(nulls_last=True)
        )
    )
    items = []
    for line in rows[: base.LIMIT]:
        owner = line.action_owner.full_name if line.action_owner_id else _("sans responsable")
        criticality = line.criticality if line.criticality is not None else "—"
        items.append(
            _item(
                line.fmea_id,
                "fmea",
                line.fmea.code,
                _short(line.recommended_action),
                f"C = {criticality} · {owner}",
                state=line.action_status,
                date=_moment(line.action_due_on, user),
                overdue=bool(line.action_due_on and line.action_due_on < today),
            )
        )
    values = [
        base._value("overdue", _("En retard"), rows.filter(action_due_on__lt=today).count()),
        base._value("todo", _("À faire"), rows.count()),
        base._value(
            "unassigned", _("Sans responsable"), rows.filter(action_owner__isnull=True).count()
        ),
    ]
    return base._result("fmea_actions", rows.count(), items, values)
