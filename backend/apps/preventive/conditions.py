"""Champs du filtre sur mesure des plans préventifs (bloc 5.1, E64)."""

from datetime import timedelta

from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.conditions import Field, Schema, choices_of, organisation_of, register

PLAN = _("Plan")
DUE = [("overdue", _("En retard")), ("week", _("Sous 7 jours")), ("month", _("Sous 30 jours"))]


def due_q(values, today) -> Q:
    """Échéances relatives à aujourd'hui ; « en retard » ne compte que les plans actifs."""
    q = Q()
    for value in values:
        if value == "overdue":
            q |= Q(next_due_date__lt=today, status="ACTIVE")
        else:
            days = 7 if value == "week" else 30
            q |= Q(next_due_date__gte=today, next_due_date__lte=today + timedelta(days=days))
    return q


def _due(operator, value, ctx) -> Q:
    from apps.common.conditions import _choices, get_schema

    q = due_q(_choices(get_schema("pm_plans").field("due"), value), ctx.today)
    return q if operator == "in" else ~q


def _job_plans(ctx, search):
    from apps.preventive.models import JobPlan

    return JobPlan.objects.filter(organisation_id=organisation_of(ctx)).order_by("code")


def register_conditions() -> None:
    from apps.preventive.models import PMPlanStatus, TriggerType
    from apps.work.conditions import _assets, _lookup_label, _lookups, _teams

    register(
        Schema(
            "pm_plans",
            [
                Field(
                    "asset",
                    _("Machine (et composants)"),
                    PLAN,
                    "tree",
                    tree_paths=("asset__path",),
                    options=_assets,
                    suggest=True,
                ),
                Field(
                    "job_plan",
                    _("Gamme"),
                    PLAN,
                    "ref",
                    lookup="job_plan",
                    options=_job_plans,
                    suggest=True,
                ),
                Field(
                    "status",
                    _("Statut"),
                    PLAN,
                    "choice",
                    lookup="status",
                    choices=choices_of(PMPlanStatus),
                ),
                Field(
                    "trigger_type",
                    _("Déclencheur"),
                    PLAN,
                    "choice",
                    lookup="triggers__trigger_type",
                    choices=choices_of(TriggerType),
                    many=True,
                ),
                Field(
                    "due",
                    _("Échéance"),
                    PLAN,
                    "choice",
                    q=_due,
                    choices=DUE,
                    operators=["in", "not_in"],
                ),
                Field(
                    "next_due_date",
                    _("Prochaine échéance"),
                    PLAN,
                    "date",
                    lookup="next_due_date",
                ),
                Field(
                    "wo_type",
                    _("Type d'OT"),
                    PLAN,
                    "ref",
                    lookup="wo_type",
                    options=_lookups("wo_type"),
                    option_label=_lookup_label,
                    search=("code", "label_fr"),
                ),
                Field("team", _("Équipe"), PLAN, "ref", lookup="team", options=_teams),
                Field("name", _("Nom"), PLAN, "text", lookup="name"),
            ],
        )
    )
