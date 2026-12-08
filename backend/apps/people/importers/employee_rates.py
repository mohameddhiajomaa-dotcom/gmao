"""Import des taux individuels (administrateur) : la personne est retrouvée par son matricule,
sinon par sa référence externe (ERP, paie). Chaque ligne importée est journalisée (SPEC 9.12)."""

from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.core.importers import ImportColumn, Importer, RowError
from apps.people.importers.labor_rates import (
    COST_HELP,
    DATE_HELP,
    SOURCE_HELP,
    rate_fields,
    save_rate,
)
from apps.people.models import AccessAction, Employee, EmployeeRate
from apps.people.services import rates, sensitive


class EmployeeRatesImporter(Importer):
    resource = "employee_rates"
    label = gettext_lazy("Taux horaires individuels")
    permission = "people.add_employeerate"
    columns = [
        ImportColumn(
            "employee_number",
            gettext_lazy("Matricule"),
            required=True,
            help=gettext_lazy("Matricule de la fiche, ou sa référence externe (ERP, paie)."),
        ),
        ImportColumn("hourly_cost", gettext_lazy("Coût horaire"), required=True, help=COST_HELP),
        ImportColumn("valid_from", gettext_lazy("Date d'effet"), required=True, help=DATE_HELP),
        ImportColumn("source", gettext_lazy("Source"), help=SOURCE_HELP),
        ImportColumn("external_ref", gettext_lazy("Référence externe")),
    ]

    def example(self) -> dict[str, str]:
        return {
            "employee_number": "M0006",
            "hourly_cost": "21,000",
            "valid_from": "01/01/2026",
            "source": "ERP",
        }

    @transaction.atomic
    def import_row(self, values: dict[str, str], *, job) -> None:
        raw = values["employee_number"].strip()
        staff = Employee.objects.filter(organisation=job.organisation)
        employee = staff.filter(employee_number__iexact=raw).first() or (
            staff.filter(~Q(external_ref=""), external_ref__iexact=raw).first()
        )
        if employee is None:
            raise RowError("employee_number", _("Personne inconnue : %(code)s.") % {"code": raw})
        fields = rate_fields(values)
        existing = EmployeeRate.objects.filter(
            employee=employee, valid_from=fields["valid_from"]
        ).first()
        save_rate(
            existing,
            fields,
            add=lambda **rate: rates.add_employee_rate(employee, actor=job.user, **rate),
            update=lambda rate, **changes: rates.update_employee_rate(
                rate, actor=job.user, **changes
            ),
            columns={column.key for column in self.columns},
        )
        sensitive.log_access(
            viewer=job.user, employee=employee, action=AccessAction.UPDATE, fields=["hourly_rate"]
        )
