"""Import des coûts horaires standard (contrats de travail, export ERP) : même métier, même
catégorie et même date d'effet → coût mis à jour ; date postérieure → nouveau taux, l'ancien se
clôt la veille (D25, E31)."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.core.importers import ImportColumn, Importer, RowError
from apps.core.importers.helpers import as_row_error, choice, parse_date, parse_decimal
from apps.people.models import EmployeeCategory, LaborRate, RateSource, Trade
from apps.people.services import rates

SOURCE_HELP = gettext_lazy("Saisie, Contrat de travail ou ERP ; vide : Contrat de travail.")
COST_HELP = gettext_lazy("En TND, jusqu'à trois décimales.")
DATE_HELP = gettext_lazy("JJ/MM/AAAA ; le taux en vigueur se clôt la veille.")


def rate_fields(values: dict[str, str]) -> dict:
    """Coût, date d'effet, source et référence d'une ligne (taux standard ou individuel)."""
    raw_source = values.get("source", "").strip()
    return {
        "hourly_cost": parse_decimal(values["hourly_cost"], "hourly_cost"),
        "valid_from": parse_date(values["valid_from"], "valid_from"),
        "source": choice(raw_source, RateSource.choices, "source") if raw_source else None,
        "external_ref": values.get("external_ref", "").strip(),
    }


def save_rate(existing, fields: dict, *, add, update, columns: set[str]):
    """Même date d'effet : coût mis à jour (source et référence gardées si vides) ; sinon ajout."""
    try:
        if existing is not None:
            changes = {"hourly_cost": fields["hourly_cost"]}
            if fields["source"]:
                changes["source"] = fields["source"]
            if fields["external_ref"]:
                changes["external_ref"] = fields["external_ref"]
            return update(existing, **changes)
        return add(
            hourly_cost=fields["hourly_cost"],
            valid_from=fields["valid_from"],
            source=fields["source"] or RateSource.CONTRACT,
            external_ref=fields["external_ref"],
        )
    except ValidationError as error:
        raise as_row_error(error, columns) from error


class LaborRatesImporter(Importer):
    resource = "labor_rates"
    label = gettext_lazy("Coûts horaires standard")
    permission = "people.add_laborrate"
    columns = [
        ImportColumn("trade", gettext_lazy("Métier (code)"), required=True),
        ImportColumn(
            "category",
            gettext_lazy("Catégorie"),
            required=True,
            help=gettext_lazy("Opérateur, Technicien, Agent de maîtrise ou Cadre."),
        ),
        ImportColumn("hourly_cost", gettext_lazy("Coût horaire"), required=True, help=COST_HELP),
        ImportColumn("valid_from", gettext_lazy("Date d'effet"), required=True, help=DATE_HELP),
        ImportColumn("source", gettext_lazy("Source"), help=SOURCE_HELP),
        ImportColumn("external_ref", gettext_lazy("Référence externe")),
    ]

    def example(self) -> dict[str, str]:
        return {
            "trade": "MEC",
            "category": "Technicien",
            "hourly_cost": "18,500",
            "valid_from": "01/01/2026",
            "source": "Contrat de travail",
        }

    @transaction.atomic
    def import_row(self, values: dict[str, str], *, job) -> None:
        organisation = job.organisation
        code = values["trade"].strip()
        trade = Trade.objects.filter(organisation=organisation, code__iexact=code).first()
        if trade is None:
            raise RowError("trade", _("Métier inconnu : %(code)s.") % {"code": code})
        category = choice(values["category"], EmployeeCategory.choices, "category")
        fields = rate_fields(values)
        existing = LaborRate.objects.filter(
            trade=trade, category=category, valid_from=fields["valid_from"]
        ).first()
        save_rate(
            existing,
            fields,
            add=lambda **rate: rates.add_labor_rate(
                organisation=organisation,
                trade=trade,
                category=category,
                actor=job.user,
                **rate,
            ),
            update=lambda rate, **changes: rates.update_labor_rate(rate, actor=job.user, **changes),
            columns={column.key for column in self.columns},
        )
