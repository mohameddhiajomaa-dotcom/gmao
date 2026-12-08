"""Import des fournisseurs et autres tiers (SPEC § 1 : « Import … fournisseurs »)."""

from functools import lru_cache

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django_countries import countries

from apps.core.importers import ImportColumn, Importer, RowError
from apps.core.models import Company, CompanyType
from apps.core.services.companies import create_company, update_company
from apps.core.services.imports import normalise

DAY_FIELDS = ("manufacturing_days", "transport_days", "customs_days")


def _types(raw: str) -> list[str]:
    by_label = {normalise(str(label)): value for value, label in CompanyType.choices}
    found = []
    for token in (part.strip() for part in raw.split(",")):
        if not token:
            continue
        value = (
            token.upper() if token.upper() in CompanyType.values else by_label.get(normalise(token))
        )
        if value is None:
            raise RowError("types", _("Type inconnu : %(type)s.") % {"type": token})
        if value not in found:
            found.append(value)
    if not found:
        raise RowError("types", _("Ce champ est obligatoire."))
    return found


@lru_cache(maxsize=1)
def _country_names() -> dict[str, str]:
    """Nom du pays (français ou anglais, sans accents ni casse) → code ISO."""
    names: dict[str, str] = {}
    for language in ("en", "fr"):
        with translation.override(language):
            for code, name in countries:
                names[normalise(str(name))] = code
    return names


def _country(raw: str, default: str) -> str:
    if not raw:
        return default
    if raw.upper() in dict(countries):
        return raw.upper()
    code = _country_names().get(normalise(raw))
    if code:
        return code
    raise RowError("country", _("Pays inconnu : %(country)s.") % {"country": raw})


class SuppliersImporter(Importer):
    resource = "suppliers"
    label = gettext_lazy("Fournisseurs et tiers")
    permission = "core.add_company"
    columns = [
        ImportColumn("code", gettext_lazy("Code"), help=gettext_lazy("Vide : numéro automatique.")),
        ImportColumn("name", gettext_lazy("Raison sociale"), required=True),
        ImportColumn(
            "types",
            gettext_lazy("Types"),
            required=True,
            help=gettext_lazy("Libellés ou codes séparés par des virgules."),
        ),
        ImportColumn("country", gettext_lazy("Pays"), help=gettext_lazy("Code ISO ou nom.")),
        ImportColumn("tax_id", gettext_lazy("Identifiant fiscal")),
        ImportColumn("phone", gettext_lazy("Téléphone")),
        ImportColumn("email", gettext_lazy("Adresse e-mail")),
        ImportColumn("address", gettext_lazy("Adresse")),
        ImportColumn("manufacturing_days", gettext_lazy("Fabrication (j)")),
        ImportColumn("transport_days", gettext_lazy("Transport (j)")),
        ImportColumn("customs_days", gettext_lazy("Dédouanement (j)")),
    ]

    def example(self) -> dict[str, str]:
        return {
            "name": "Hydraulique Sfax Services",
            "types": "Réparateur",
            "country": "TN",
            "phone": "+216 74 000 000",
            "manufacturing_days": "5",
            "transport_days": "1",
            "customs_days": "0",
        }

    def import_row(self, values: dict[str, str], *, job) -> None:
        organisation = job.organisation
        data = {
            "name": values["name"],
            "types": _types(values["types"]),
            "country": _country(values.get("country", ""), str(organisation.country)),
        }
        for key in ("tax_id", "phone", "address"):
            if values.get(key):
                data[key] = values[key]
        if values.get("email"):
            try:
                validate_email(values["email"])
            except ValidationError as error:
                raise RowError("email", _("Adresse e-mail invalide.")) from error
            data["email"] = values["email"]
        for key in DAY_FIELDS:
            if values.get(key):
                if not values[key].isdigit():
                    raise RowError(key, _("Nombre entier attendu."))
                data[key] = int(values[key])

        companies = Company.objects.filter(organisation=organisation)
        code = values.get("code", "").strip().upper()
        existing = (
            companies.filter(code=code).first()
            if code
            else companies.filter(name__iexact=values["name"]).first()
        )
        if existing is not None:
            update_company(existing, {**data, "updated_by": job.user})
        else:
            create_company(
                organisation=organisation,
                data={**data, "code": code, "created_by": job.user, "updated_by": job.user},
            )
