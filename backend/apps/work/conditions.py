"""Champs du filtre sur mesure (bloc 6.3, E62) : ordres de travail et demandes d'intervention."""

from django.db.models import Q
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from apps.common.conditions import Field, Schema, choices_of, organisation_of, register

OT, MACHINE = _("OT"), _("Machine")


def _site(rows, ctx, path="site_id"):
    return rows.filter(**{path: ctx.site_id}) if ctx.site_id else rows


def _assets(ctx, search):
    from apps.assets.models import Asset

    return _site(Asset.objects.filter(site__organisation_id=organisation_of(ctx)), ctx).order_by(
        "code"
    )


def _locations(ctx, search):
    from apps.locations.models import Location

    rows = Location.objects.filter(site__organisation_id=organisation_of(ctx))
    return _site(rows, ctx).order_by("code")


def _lookups(domain):
    def rows(ctx, search):
        from apps.core.models import LookupValue

        return LookupValue.objects.filter(
            organisation_id=organisation_of(ctx), domain=domain
        ).order_by("rank", "label_fr")

    return rows


def _teams(ctx, search):
    from apps.people.models import Team

    return _site(Team.objects.filter(site__organisation_id=organisation_of(ctx)), ctx).order_by(
        "name"
    )


def _employees(ctx, search):
    from apps.people.models import Employee

    rows = Employee.objects.filter(organisation_id=organisation_of(ctx))
    return _site(rows, ctx).order_by("last_name", "first_name")


def _trades(ctx, search):
    from apps.people.models import Trade

    return Trade.objects.filter(organisation_id=organisation_of(ctx)).order_by("code")


def _statuses(ctx, search):
    from apps.work.models import WorkOrderStatus

    return WorkOrderStatus.objects.filter(organisation_id=organisation_of(ctx)).order_by("rank")


def _plans(ctx, search):
    from apps.preventive.models import PMPlan

    rows = PMPlan.objects.filter(site__organisation_id=organisation_of(ctx))
    return _site(rows, ctx).order_by("code")


def _classes(ctx, search):
    from apps.assets.models import AssetClass

    return AssetClass.objects.filter(organisation_id=organisation_of(ctx)).order_by("code")


def _cost_centers(ctx, search):
    from apps.core.models import CostCenter

    rows = CostCenter.objects.filter(site__organisation_id=organisation_of(ctx))
    return _site(rows, ctx).order_by("code")


def _users(ctx, search):
    from apps.core.models import User

    return User.objects.filter(organisation_id=organisation_of(ctx)).order_by(
        "last_name", "first_name"
    )


def _lookup_label(row) -> str:
    return row.label_for(get_language()) if hasattr(row, "label_for") else row.label_fr


def _person(row) -> str:
    return row.full_name


def _overdue(operator, value, ctx) -> Q:
    from apps.work.models.workflow import OPEN_STATES

    late = Q(due_date__lt=ctx.now, base_state__in=OPEN_STATES)
    return late if operator == "is_true" else ~late


def _wo_categories():
    from apps.core.lookup_domains import DOMAINS

    return list(DOMAINS["wo_type"].categories)


PEOPLE = ("first_name", "last_name")


def register_conditions() -> None:
    from apps.assets.models import Criticality
    from apps.work.models import BaseState
    from apps.work.models.requests import RequestSource, RequestStatus, Urgency

    asset = Field(
        "asset",
        _("Machine (et composants)"),
        MACHINE,
        "tree",
        tree_paths=("asset__path",),
        options=_assets,
        suggest=True,
    )
    location = Field(
        "location",
        _("Emplacement (et dessous)"),
        MACHINE,
        "tree",
        tree_paths=("location__path", "asset__location__path"),
        options=_locations,
        suggest=True,
    )
    register(
        Schema(
            "work_orders",
            [
                Field(
                    "wo_type",
                    _("Type"),
                    OT,
                    "ref",
                    lookup="wo_type",
                    options=_lookups("wo_type"),
                    option_label=_lookup_label,
                    search=("code", "label_fr"),
                ),
                Field(
                    "wo_category",
                    _("Catégorie de type"),
                    OT,
                    "choice",
                    lookup="wo_type__system_category",
                    choices=_wo_categories(),
                ),
                Field(
                    "status",
                    _("Statut"),
                    OT,
                    "ref",
                    lookup="status",
                    options=_statuses,
                    option_label=_lookup_label,
                    search=("code", "label_fr"),
                ),
                Field(
                    "base_state",
                    _("État système"),
                    OT,
                    "choice",
                    lookup="base_state",
                    choices=choices_of(BaseState),
                ),
                Field(
                    "priority",
                    _("Priorité"),
                    OT,
                    "choice",
                    lookup="priority",
                    choices=[(str(n), f"P{n}") for n in range(1, 6)],
                ),
                Field("team", _("Équipe"), OT, "ref", lookup="team", options=_teams, suggest=True),
                Field(
                    "lead_employee",
                    _("Responsable"),
                    OT,
                    "ref",
                    lookup="lead_employee",
                    options=_employees,
                    option_label=_person,
                    search=PEOPLE,
                ),
                Field(
                    "employee",
                    _("Intervenant"),
                    OT,
                    "ref",
                    lookup="assignments__employee",
                    options=_employees,
                    option_label=_person,
                    search=PEOPLE,
                    many=True,
                    suggest=True,
                ),
                Field(
                    "trade",
                    _("Métier prévu"),
                    OT,
                    "ref",
                    lookup="assignments__trade",
                    options=_trades,
                    many=True,
                ),
                Field("pm_plan", _("Plan préventif"), OT, "ref", lookup="pm_plan", options=_plans),
                Field("due_date", _("Échéance"), OT, "datetime", lookup="due_date"),
                Field("pm_due_date", _("Échéance préventive"), OT, "date", lookup="pm_due_date"),
                Field("planned_start", _("Début prévu"), OT, "datetime", lookup="planned_start"),
                Field("created_at", _("Créé le"), OT, "datetime", lookup="created_at"),
                Field(
                    "estimated_hours", _("Heures estimées"), OT, "number", lookup="estimated_hours"
                ),
                Field(
                    "production_stopped",
                    _("Arrêt de production"),
                    OT,
                    "bool",
                    lookup="production_stopped",
                ),
                Field("overdue", _("En retard"), OT, "bool", q=_overdue),
                Field("title", _("Titre"), OT, "text", lookup="title"),
                asset,
                location,
                Field(
                    "asset_criticality",
                    _("Criticité de la machine"),
                    MACHINE,
                    "choice",
                    lookup="asset__criticality",
                    choices=choices_of(Criticality),
                ),
                Field(
                    "asset_class",
                    _("Famille de la machine"),
                    MACHINE,
                    "ref",
                    lookup="asset__asset_class",
                    options=_classes,
                ),
                Field(
                    "cost_center",
                    _("Centre de coût"),
                    MACHINE,
                    "ref",
                    lookup="cost_center",
                    options=_cost_centers,
                ),
            ],
        )
    )
    request = _("Demande")
    register(
        Schema(
            "work_requests",
            [
                Field(
                    "status",
                    _("Statut"),
                    request,
                    "choice",
                    lookup="status",
                    choices=choices_of(RequestStatus),
                ),
                Field(
                    "urgency",
                    _("Urgence"),
                    request,
                    "choice",
                    lookup="urgency",
                    choices=choices_of(Urgency),
                ),
                Field(
                    "source",
                    _("Source"),
                    request,
                    "choice",
                    lookup="source",
                    choices=choices_of(RequestSource),
                ),
                Field(
                    "symptom",
                    _("Symptôme"),
                    request,
                    "ref",
                    lookup="symptom",
                    options=_lookups("symptom"),
                    option_label=_lookup_label,
                    search=("code", "label_fr"),
                ),
                Field(
                    "production_stopped",
                    _("Arrêt de production"),
                    request,
                    "bool",
                    lookup="production_stopped",
                ),
                Field("requested_at", _("Demandée le"), request, "datetime", lookup="requested_at"),
                Field(
                    "requested_by",
                    _("Demandeur"),
                    request,
                    "ref",
                    lookup="requested_by",
                    options=_users,
                    option_label=_person,
                    search=PEOPLE,
                ),
                Field("title", _("Titre"), request, "text", lookup="title"),
                Field(
                    "asset",
                    _("Machine (et composants)"),
                    MACHINE,
                    "tree",
                    tree_paths=("asset__path",),
                    options=_assets,
                    suggest=True,
                ),
                Field(
                    "location",
                    _("Emplacement (et dessous)"),
                    MACHINE,
                    "tree",
                    tree_paths=("location__path", "asset__location__path"),
                    options=_locations,
                    suggest=True,
                ),
            ],
        )
    )
