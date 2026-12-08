"""Widgets du personnel de la phase 3 (lot 24, E79) : formations à venir, feuilles de temps
à valider.

Importé en fin de `widgets` (utilise ses aides)."""

from datetime import datetime, time, timedelta

from django.db.models import Count
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.analytics import widgets as base

VIEW_TRAINING = "people.view_training"
VALIDATE_TIMESHEETS = ("work.validate_timesheet", "work.validate_team_timesheet")


def upcoming_trainings(user, filters) -> dict:
    """Formations prévues des 30 prochains jours, et celles dont la date est passée sans être
    déclarées réalisées (à clôturer) en tête."""
    from apps.people.models import Training, TrainingStatus

    today = timezone.localdate()
    rows = list(
        Training.objects.filter(
            site_id__in=base._site_ids(user, VIEW_TRAINING, filters),
            status=TrainingStatus.PLANNED,
            starts_on__lte=today + timedelta(days=30),
        )
        .annotate(people=Count("participations"))
        .order_by("starts_on", "title")
    )
    tz = base._tz(user)
    items = [
        {
            "id": row.pk,
            "kind": "training",
            "code": row.starts_on.strftime("%d/%m"),
            "title": row.title,
            "detail": _("%(count)s inscrit(s)") % {"count": row.people},
            "state": "",
            "state_label": "",
            "color": "#d97706" if row.starts_on < today else "",
            "date": datetime.combine(row.starts_on, time.min, tzinfo=tz),
            "overdue": row.starts_on < today,
        }
        for row in rows[: base.LIMIT]
    ]
    late = sum(1 for row in rows if row.starts_on < today)
    values = [
        base._value("next_30", _("Dans les 30 jours"), len(rows) - late),
        base._value("to_close", _("À déclarer réalisées"), late),
    ]
    return base._result("upcoming_trainings", len(rows), items, values)


def timesheets_to_validate(user, filters) -> dict:
    """Feuilles soumises que l'utilisateur peut décider (son équipe ou ses sites), les plus
    anciennes d'abord ; jamais la sienne."""
    from apps.work.api.timesheets import readable, to_validate

    rows = list(
        to_validate(user, readable(user))
        .select_related("employee")
        .order_by("week_start", "employee__last_name")
    )
    site_ids = base._site_ids(user, "work.validate_timesheet", filters) if filters.sites else None
    if site_ids is not None:
        rows = [row for row in rows if row.employee.site_id in site_ids]
    tz = base._tz(user)
    items = [
        {
            "id": row.pk,
            "kind": "timesheet",
            "code": row.week_start.strftime("%d/%m"),
            "title": row.employee.full_name,
            "detail": _("%(hours)s h, dont %(extra)s h au-delà du poste")
            % {"hours": row.total_hours or 0, "extra": row.overtime_hours or 0},
            "state": "",
            "state_label": "",
            "color": "#d97706" if (row.overtime_hours or 0) > 0 else "",
            "date": datetime.combine(row.week_start, time.min, tzinfo=tz),
            "overdue": False,
        }
        for row in rows[: base.LIMIT]
    ]
    values = [
        base._value("submitted", _("Soumises"), len(rows)),
        base._value(
            "over", _("Avec dépassement"), sum(1 for row in rows if (row.overtime_hours or 0) > 0)
        ),
    ]
    return base._result("timesheets_to_validate", len(rows), items, values)
