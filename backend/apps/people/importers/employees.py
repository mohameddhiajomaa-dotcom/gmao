"""Import du personnel : un matricule existant met la fiche à jour, sinon elle est créée."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.core.importers import ImportColumn, Importer, RowError
from apps.core.importers.helpers import choice, company_by_name_or_code, parse_date, site_by_code
from apps.people.models import (
    ContractType,
    Department,
    Employee,
    EmployeeCategory,
    JobTitle,
    Team,
    Trade,
)
from apps.people.services import employees as employee_services

# Champs des services → colonnes du fichier (erreur rapportée sur la bonne colonne).
SERVICE_COLUMNS = {
    "employee_number": "employee_number",
    "first_name": "first_name",
    "last_name": "last_name",
    "job_title": "job_title",
    "department": "department",
    "manager": "manager",
    "team": "team",
    "employer_company": "employer_company",
    "user": "",
    "trades": "trades",
    "primary_trade": "trades",
    "work_email": "work_email",
}


def _by_code(model, raw: str, column: str, label: str, **filters):
    raw = raw.strip()
    if not raw:
        return None
    found = model.objects.filter(code__iexact=raw, **filters).first()
    if found is None:
        raise RowError(
            column, _("%(label)s inconnu(e) : %(code)s.") % {"label": label, "code": raw}
        )
    return found


class EmployeesImporter(Importer):
    resource = "employees"
    label = gettext_lazy("Personnel")
    permission = "people.add_employee"
    columns = [
        ImportColumn(
            "site", gettext_lazy("Site"), required=True, help=gettext_lazy("Code du site.")
        ),
        ImportColumn("employee_number", gettext_lazy("Matricule"), required=True),
        ImportColumn("last_name", gettext_lazy("Nom"), required=True),
        ImportColumn("first_name", gettext_lazy("Prénom"), required=True),
        ImportColumn("job_title", gettext_lazy("Fonction (code)")),
        ImportColumn("department", gettext_lazy("Service (code)")),
        ImportColumn("team", gettext_lazy("Équipe (code)")),
        ImportColumn(
            "manager",
            gettext_lazy("Responsable (matricule)"),
            help=gettext_lazy("Présent ou plus haut dans le fichier."),
        ),
        ImportColumn("hire_date", gettext_lazy("Date d'embauche")),
        ImportColumn(
            "contract_type",
            gettext_lazy("Contrat"),
            help=gettext_lazy("CDI, CDD, Intérim, Stagiaire, Sous-traitant."),
        ),
        ImportColumn("category", gettext_lazy("Catégorie")),
        ImportColumn("work_phone", gettext_lazy("Téléphone")),
        ImportColumn("work_email", gettext_lazy("E-mail")),
        ImportColumn(
            "trades",
            gettext_lazy("Métiers (codes)"),
            help=gettext_lazy("Séparés par des virgules ; le premier est le métier principal."),
        ),
        ImportColumn("employer_company", gettext_lazy("Société (sous-traitant)")),
        ImportColumn("external_ref", gettext_lazy("Référence externe")),
    ]

    def example(self) -> dict[str, str]:
        return {
            "site": "SFX",
            "employee_number": "M0042",
            "last_name": "Ben Ali",
            "first_name": "Amine",
            "job_title": "TECH",
            "manager": "M0003",
            "contract_type": "CDI",
            "trades": "MEC, HYD",
        }

    def _fields(self, values: dict[str, str], organisation, site) -> tuple[dict, list | None]:
        """Champs de la fiche ; une cellule vide n'en donne pas (valeur gardée à la mise à jour)."""
        in_org = {"organisation": organisation}
        fields: dict = {}
        lookups = (
            ("job_title", JobTitle, _("Fonction"), in_org),
            ("department", Department, _("Service"), in_org),
            ("team", Team, _("Équipe"), {"site": site}),
        )
        for column, model, label, filters in lookups:
            found = _by_code(model, values.get(column, ""), column, label, **filters)
            if found is not None:
                fields[column] = found
        number = values.get("manager", "").strip()
        if number:
            manager = Employee.objects.filter(
                organisation=organisation, employee_number__iexact=number
            ).first()
            if manager is None:
                raise RowError("manager", _("Responsable inconnu : %(code)s.") % {"code": number})
            fields["manager"] = manager
        hired = parse_date(values.get("hire_date", ""), "hire_date")
        if hired is not None:
            fields["hire_date"] = hired
        for column, options in (
            ("contract_type", ContractType.choices),
            ("category", EmployeeCategory.choices),
        ):
            if values.get(column, "").strip():
                fields[column] = choice(values[column], options, column)
        for column in ("work_phone", "work_email", "external_ref", "first_name", "last_name"):
            if values.get(column, "").strip():
                fields[column] = values[column].strip()
        company = company_by_name_or_code(
            organisation, values.get("employer_company", ""), "employer_company"
        )
        if company is not None:
            fields["employer_company"] = company
        trades = None
        codes = [code.strip() for code in values.get("trades", "").split(",") if code.strip()]
        if codes:
            trades = [_by_code(Trade, code, "trades", _("Métier"), **in_org) for code in codes]
        return fields, trades

    @transaction.atomic
    def import_row(self, values: dict[str, str], *, job) -> None:
        organisation = job.organisation
        site = site_by_code(organisation, values["site"])
        fields, trades = self._fields(values, organisation, site)
        number = values["employee_number"].strip()
        existing = Employee.objects.filter(
            organisation=organisation, employee_number__iexact=number
        ).first()
        try:
            if existing is None:
                employee_services.create_employee(
                    site=site,
                    employee_number=number,
                    actor=job.user,
                    trades=trades or [],
                    **fields,
                )
            else:
                employee_services.update_employee(
                    existing, site=site, trades=trades, actor=job.user, **fields
                )
        except ValidationError as error:
            field, messages = next(iter(error.message_dict.items()))
            raise RowError(SERVICE_COLUMNS.get(field, ""), messages[0]) from error
