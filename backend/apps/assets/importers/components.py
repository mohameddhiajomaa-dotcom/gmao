"""Import des sous-ensembles et composants, rattachés à une machine ou un sous-ensemble."""

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.assets.models import Asset, AssetClass, LifeUnit
from apps.assets.services import assets as asset_services
from apps.core.importers import ImportColumn, Importer, RowError
from apps.core.importers.helpers import (
    as_row_error,
    choice,
    company_by_name_or_code,
    parse_attributes,
    parse_date,
    parse_decimal,
    site_by_code,
)

NATURES = (
    ("SUB_ASSEMBLY", gettext_lazy("Sous-ensemble")),
    ("COMPONENT", gettext_lazy("Composant")),
)


class ComponentsImporter(Importer):
    resource = "components"
    label = gettext_lazy("Composants")
    permission = "assets.add_asset"
    columns = [
        ImportColumn(
            "site", gettext_lazy("Site"), required=True, help=gettext_lazy("Code du site.")
        ),
        ImportColumn(
            "parent",
            gettext_lazy("Parent (code)"),
            required=True,
            help=gettext_lazy("Machine ou sous-ensemble, présent ou plus haut dans le fichier."),
        ),
        ImportColumn("code", gettext_lazy("Code"), required=True),
        ImportColumn("name", gettext_lazy("Désignation"), required=True),
        ImportColumn(
            "node_type",
            gettext_lazy("Nature"),
            required=True,
            help=gettext_lazy("Sous-ensemble ou Composant."),
        ),
        ImportColumn("asset_class", gettext_lazy("Type (code)")),
        ImportColumn("manufacturer", gettext_lazy("Fabricant")),
        ImportColumn("manufacturer_ref", gettext_lazy("Référence fabricant")),
        ImportColumn("installed_on", gettext_lazy("Date de montage")),
        ImportColumn("expected_life_value", gettext_lazy("Durée de vie")),
        ImportColumn(
            "expected_life_unit",
            gettext_lazy("Unité de durée"),
            help=gettext_lazy("Heures ou Cycles."),
        ),
        ImportColumn("attributes", gettext_lazy("Attributs")),
    ]

    def example(self) -> dict[str, str]:
        return {
            "site": "SFX",
            "parent": "PR-400",
            "code": "PR-400-M9",
            "name": "Moteur de graissage",
            "node_type": "Composant",
            "asset_class": "MOT",
            "expected_life_value": "40000",
            "expected_life_unit": "Heures",
        }

    def import_row(self, values: dict[str, str], *, job) -> None:
        organisation = job.organisation
        site = site_by_code(organisation, values["site"])
        parent = Asset.objects.filter(site=site, code__iexact=values["parent"].strip()).first()
        if parent is None:
            raise RowError("parent", _("Parent inconnu : %(code)s.") % {"code": values["parent"]})
        node_type = choice(values["node_type"], NATURES, "node_type")
        component_type = None
        if values.get("asset_class", "").strip():
            component_type = AssetClass.objects.filter(
                organisation=organisation,
                kind="COMPONENT_TYPE",
                code__iexact=values["asset_class"].strip(),
            ).first()
            if component_type is None:
                raise RowError(
                    "asset_class", _("Type inconnu : %(code)s.") % {"code": values["asset_class"]}
                )
        fields = {
            "name": values["name"].strip(),
            "asset_class": component_type,
            "manufacturer_ref": values.get("manufacturer_ref", "").strip(),
            "installed_on": parse_date(values.get("installed_on", ""), "installed_on"),
            "attributes": parse_attributes(values.get("attributes", "")),
        }
        manufacturer = company_by_name_or_code(
            organisation, values.get("manufacturer", ""), "manufacturer"
        )
        if manufacturer is not None:
            fields["manufacturer"] = manufacturer
        life = parse_decimal(values.get("expected_life_value", ""), "expected_life_value")
        if life is not None:
            fields["expected_life_value"] = life
            unit = values.get("expected_life_unit", "")
            fields["expected_life_unit"] = (
                choice(unit, LifeUnit.choices, "expected_life_unit") if unit.strip() else ""
            )
        existing = Asset.objects.filter(site=site, code__iexact=values["code"].strip()).first()
        try:
            if existing is None:
                asset_services.create_asset(
                    user=job.user,
                    site=site,
                    node_type=node_type,
                    parent=parent,
                    code=values["code"],
                    **fields,
                )
            else:
                asset_services.update_asset(
                    existing, expected_version=existing.version, user=job.user, **fields
                )
        except ValidationError as error:
            raise as_row_error(error, {column.key for column in self.columns}) from error
