"""Champs du filtre sur mesure du personnel (bloc 6.3, E62)."""

from django.utils.translation import gettext_lazy as _

from apps.common.conditions import Field, Schema, choices_of, organisation_of, register


def _teams(ctx, search):
    from apps.people.models import Team

    rows = Team.objects.filter(site__organisation_id=organisation_of(ctx))
    return (rows.filter(site_id=ctx.site_id) if ctx.site_id else rows).order_by("name")


def _by_organisation(model_name):
    def rows(ctx, search):
        from apps.people import models

        model = getattr(models, model_name)
        return model.objects.filter(organisation_id=organisation_of(ctx)).order_by("code")

    return rows


def register_conditions() -> None:
    from apps.people.models.employees import ContractType, EmployeeStatus
    from apps.people.models.organisation import EmployeeCategory

    person = _("Personne")
    register(
        Schema(
            "employees",
            [
                Field(
                    "team", _("Équipe"), person, "ref", lookup="team", options=_teams, suggest=True
                ),
                Field(
                    "trade",
                    _("Métier"),
                    person,
                    "ref",
                    lookup="trades__trade",
                    options=_by_organisation("Trade"),
                    many=True,
                    suggest=True,
                ),
                Field(
                    "job_title",
                    _("Fonction"),
                    person,
                    "ref",
                    lookup="job_title",
                    options=_by_organisation("JobTitle"),
                ),
                Field(
                    "department",
                    _("Service"),
                    person,
                    "ref",
                    lookup="department",
                    options=_by_organisation("Department"),
                ),
                Field(
                    "category",
                    _("Catégorie"),
                    person,
                    "choice",
                    lookup="category",
                    choices=choices_of(EmployeeCategory),
                ),
                Field(
                    "status",
                    _("Statut"),
                    person,
                    "choice",
                    lookup="status",
                    choices=choices_of(EmployeeStatus),
                ),
                Field(
                    "contract_type",
                    _("Type de contrat"),
                    person,
                    "choice",
                    lookup="contract_type",
                    choices=choices_of(ContractType),
                ),
                Field("hire_date", _("Date d'embauche"), person, "date", lookup="hire_date"),
            ],
        )
    )
