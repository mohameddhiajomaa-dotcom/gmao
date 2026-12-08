"""Import des machines : création, ou mise à jour d'une machine existante (même code)."""

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.assets.models import Asset, AssetClass
from apps.assets.services import assets as asset_services
from apps.assets.services import movements
from apps.core.importers import ImportColumn, Importer, RowError
from apps.core.importers.helpers import (
    as_row_error,
    company_by_name_or_code,
    parse_attributes,
    parse_date,
    parse_decimal,
    parse_int,
    site_by_code,
)
from apps.locations.models import Location

DATES = ("commissioning_date", "purchase_date", "warranty_end")
DECIMALS = ("acquisition_cost", "replacement_value", "downtime_cost_per_hour", "installed_power_kw")
INTEGERS = ("manufacture_year", "annual_operating_hours")
ATTRIBUTES_HELP = gettext_lazy("code=valeur; code=valeur (codes des attributs de la famille).")


class AssetsImporter(Importer):
    resource = "assets"
    label = gettext_lazy("Machines")
    permission = "assets.add_asset"
    columns = [
        ImportColumn(
            "site", gettext_lazy("Site"), required=True, help=gettext_lazy("Code du site.")
        ),
        ImportColumn("code", gettext_lazy("Code"), required=True),
        ImportColumn("name", gettext_lazy("Désignation"), required=True),
        ImportColumn("asset_class", gettext_lazy("Famille (code)"), required=True),
        ImportColumn("location", gettext_lazy("Emplacement (code)")),
        ImportColumn(
            "manufacturer", gettext_lazy("Constructeur"), help=gettext_lazy("Nom ou code du tiers.")
        ),
        ImportColumn("model", gettext_lazy("Modèle")),
        ImportColumn("manufacture_year", gettext_lazy("Année")),
        ImportColumn("serial_number", gettext_lazy("N° de série")),
        ImportColumn("integrator", gettext_lazy("Intégrateur")),
        ImportColumn("commissioning_date", gettext_lazy("Mise en service")),
        ImportColumn("purchase_date", gettext_lazy("Date d'achat")),
        ImportColumn("acquisition_cost", gettext_lazy("Coût d'acquisition")),
        ImportColumn("replacement_value", gettext_lazy("Valeur de remplacement")),
        ImportColumn("warranty_end", gettext_lazy("Fin de garantie")),
        ImportColumn("downtime_cost_per_hour", gettext_lazy("Coût horaire d'arrêt")),
        ImportColumn("installed_power_kw", gettext_lazy("Puissance (kW)")),
        ImportColumn("annual_operating_hours", gettext_lazy("Heures/an")),
        ImportColumn("attributes", gettext_lazy("Attributs"), help=ATTRIBUTES_HELP),
    ]

    def example(self) -> dict[str, str]:
        return {
            "site": "SFX",
            "code": "PR-800",
            "name": "Presse hydraulique 800 t",
            "asset_class": "PRS-H",
            "location": "A-E1",
            "manufacturer": "Schuler Pressen GmbH",
            "commissioning_date": "15/03/2021",
            "downtime_cost_per_hour": "1200",
            "attributes": "force_t=800",
        }

    def _values(self, values: dict[str, str], organisation) -> dict:
        """Champs renseignés de la ligne (une cellule vide ne remplace pas une valeur)."""
        fields: dict = {}
        for key in ("name", "model", "serial_number"):
            if values.get(key, "").strip():
                fields[key] = values[key].strip()
        for key in DATES:
            value = parse_date(values.get(key, ""), key)
            if value is not None:
                fields[key] = value
        for key in DECIMALS:
            value = parse_decimal(values.get(key, ""), key)
            if value is not None:
                fields[key] = value
        for key in INTEGERS:
            value = parse_int(values.get(key, ""), key)
            if value is not None:
                fields[key] = value
        for key in ("manufacturer", "integrator"):
            company = company_by_name_or_code(organisation, values.get(key, ""), key)
            if company is not None:
                fields[key] = company
        return fields

    def import_row(self, values: dict[str, str], *, job) -> None:
        organisation = job.organisation
        site = site_by_code(organisation, values["site"])
        family = AssetClass.objects.filter(
            organisation=organisation,
            kind="MACHINE_FAMILY",
            code__iexact=values["asset_class"].strip(),
        ).first()
        if family is None:
            raise RowError(
                "asset_class", _("Famille inconnue : %(code)s.") % {"code": values["asset_class"]}
            )
        location = None
        if values.get("location", "").strip():
            location = Location.objects.filter(
                site=site, code__iexact=values["location"].strip()
            ).first()
            if location is None:
                raise RowError(
                    "location", _("Emplacement inconnu : %(code)s.") % {"code": values["location"]}
                )
        fields = self._values(values, organisation)
        attributes = parse_attributes(values.get("attributes", ""))
        existing = Asset.objects.filter(
            site=site, node_type="MACHINE", code__iexact=values["code"].strip()
        ).first()
        try:
            if existing is None:
                asset_services.create_asset(
                    user=job.user,
                    site=site,
                    node_type="MACHINE",
                    location=location,
                    asset_class=family,
                    code=values["code"],
                    attributes=attributes,
                    **fields,
                )
                return
            asset_services.update_asset(
                existing,
                expected_version=existing.version,
                user=job.user,
                asset_class=family,
                attributes={**existing.attributes, **attributes},
                **fields,
            )
            if location is not None and location.pk != existing.location_id:
                movements.move_asset(existing, location=location, reason=_("Import"), user=job.user)
        except ValidationError as error:
            raise as_row_error(error, {column.key for column in self.columns}) from error
