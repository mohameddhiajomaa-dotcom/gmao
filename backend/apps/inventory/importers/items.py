"""Import des articles : un code existant met l'article à jour, sinon il est créé."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.core.importers import ImportColumn, Importer, RowError, require_update
from apps.core.importers.helpers import (
    as_row_error,
    choice,
    company_by_name_or_code,
    parse_attributes,
    parse_decimal,
)
from apps.core.models import UnitOfMeasure
from apps.inventory.models import (
    Item,
    ItemCategory,
    ItemCriticality,
    ReferenceType,
    StockPolicy,
    Tracking,
)
from apps.inventory.references import normalize
from apps.inventory.services import items as item_services
from apps.inventory.services import references as reference_services
from apps.inventory.services.categories import effective_attributes

FLAGS = (
    ("is_strategic", gettext_lazy("stratégique")),
    ("is_consumable", gettext_lazy("consommable")),
    ("is_repairable", gettext_lazy("réparable")),
)
# Colonnes de la fiche : la clé du service et le nom de la colonne d'erreur.
SERVICE_COLUMNS = {
    "category": "subfamily",
    "stock_unit": "stock_unit",
    "purchase_unit": "purchase_unit",
    "purchase_factor": "purchase_factor",
    "code": "code",
    "name": "name",
    "reference_cost": "reference_cost",
}


def _flags(raw: str) -> dict[str, bool]:
    wanted = [part.strip() for part in raw.split(",") if part.strip()]
    found = {field: False for field, _label in FLAGS}
    for part in wanted:
        found[choice(part, FLAGS, "flags")] = True
    return found


def _unit(organisation, raw: str, column: str):
    raw = raw.strip()
    unit = UnitOfMeasure.objects.filter(organisation=organisation, code__iexact=raw).first()
    if unit is None:
        raise RowError(column, _("Unité inconnue : %(code)s.") % {"code": raw})
    return unit


def _row_error(error: ValidationError) -> RowError:
    for field, messages in error.message_dict.items():
        if field.startswith("attributes."):
            return RowError("attributes", f"{field.split('.', 1)[1]} : {messages[0]}")
        return RowError(SERVICE_COLUMNS.get(field, ""), messages[0])
    return as_row_error(error, set())


class ItemsImporter(Importer):
    resource = "items"
    label = gettext_lazy("Articles")
    permission = "inventory.add_item"
    columns = [
        ImportColumn("family", gettext_lazy("Famille (code)"), required=True),
        ImportColumn("subfamily", gettext_lazy("Sous-famille (code)"), required=True),
        ImportColumn(
            "code",
            gettext_lazy("Code"),
            help=gettext_lazy("Vide : attribué dans la sous-famille ; existant : mise à jour."),
        ),
        ImportColumn(
            "name", gettext_lazy("Désignation"), help=gettext_lazy("Vide : gabarit de la famille.")
        ),
        ImportColumn("stock_unit", gettext_lazy("Unité de sortie"), required=True),
        ImportColumn("purchase_unit", gettext_lazy("Unité d'achat")),
        ImportColumn(
            "purchase_factor",
            gettext_lazy("Facteur"),
            help=gettext_lazy("Unités de sortie par unité d'achat."),
        ),
        ImportColumn(
            "criticality",
            gettext_lazy("Criticité"),
            help=gettext_lazy("Vitale, Importante, Standard."),
        ),
        ImportColumn(
            "flags",
            gettext_lazy("Type"),
            help=gettext_lazy("stratégique, consommable, réparable (séparés par des virgules)."),
        ),
        ImportColumn(
            "stock_policy", gettext_lazy("Gestion"), help=gettext_lazy("Stockée ou Non stockée.")
        ),
        ImportColumn(
            "tracking",
            gettext_lazy("Traçabilité"),
            help=gettext_lazy("Aucune, Par lot, Par n° de série."),
        ),
        ImportColumn("reference_cost", gettext_lazy("Coût de référence")),
        ImportColumn("oem_reference", gettext_lazy("Réf. OEM")),
        ImportColumn("oem_maker", gettext_lazy("Fabricant OEM")),
        ImportColumn("builder_reference", gettext_lazy("Réf. constructeur")),
        ImportColumn("builder", gettext_lazy("Constructeur")),
        ImportColumn(
            "attributes",
            gettext_lazy("Attributs"),
            help=gettext_lazy("code=valeur; code=valeur (caractéristiques de la famille)."),
        ),
    ]

    def example(self) -> dict[str, str]:
        return {
            "family": "MEC",
            "subfamily": "ROU",
            "stock_unit": "pce",
            "criticality": "Vitale",
            "flags": "stratégique",
            "oem_reference": "6205-2RSH",
            "oem_maker": "SKF",
            "attributes": "ref=6205-2RS; d=25; D=52; B=15",
        }

    def _fields(self, values: dict[str, str], organisation) -> dict:
        """Champs de la fiche ; une cellule vide n'en donne pas (valeur gardée à la mise à jour)."""
        family_code = values["family"].strip().upper()
        sub_code = values["subfamily"].strip().upper()
        category = ItemCategory.objects.filter(
            organisation=organisation, parent__code=family_code, code=sub_code
        ).first()
        if category is None:
            raise RowError(
                "subfamily",
                _("Sous-famille inconnue : %(code)s.") % {"code": f"{family_code}-{sub_code}"},
            )
        fields: dict = {
            "category": category,
            "stock_unit": _unit(organisation, values["stock_unit"], "stock_unit"),
        }
        if values.get("purchase_unit", "").strip():
            fields["purchase_unit"] = _unit(organisation, values["purchase_unit"], "purchase_unit")
        decimals = {"purchase_factor": "purchase_factor", "reference_cost": "reference_cost"}
        for field, column in decimals.items():
            value = parse_decimal(values.get(column, ""), column)
            if value is not None:
                fields[field] = value
        choices = {
            "criticality": ItemCriticality.choices,
            "stock_policy": StockPolicy.choices,
            "tracking": Tracking.choices,
        }
        for field, options in choices.items():
            if values.get(field, "").strip():
                fields[field] = choice(values[field], options, field)
        if values.get("flags", "").strip():
            fields.update(_flags(values["flags"]))
        if values.get("name", "").strip():
            fields["name"] = values["name"].strip()
        return fields

    def _references(self, item: Item, values: dict[str, str], organisation, user) -> None:
        pairs = (
            (ReferenceType.OEM, "oem_reference", "oem_maker"),
            (ReferenceType.MACHINE_BUILDER, "builder_reference", "builder"),
        )
        for reference_type, column, company_column in pairs:
            reference = values.get(column, "").strip()
            if not reference:
                continue
            company = company_by_name_or_code(
                organisation, values.get(company_column, ""), company_column
            )
            exists = item.references.filter(
                reference_type=reference_type,
                company=company,
                normalized=normalize(reference),
            ).exists()
            if not exists:
                try:
                    reference_services.add_reference(
                        item,
                        reference_type=reference_type,
                        reference=reference,
                        company=company,
                        user=user,
                    )
                except ValidationError as error:
                    raise RowError(column, error.messages[0]) from error

    @transaction.atomic
    def import_row(self, values: dict[str, str], *, job) -> None:
        organisation = job.organisation
        fields = self._fields(values, organisation)
        raw_attributes = parse_attributes(values.get("attributes", ""))
        code = values.get("code", "").strip()
        existing = (
            Item.objects.filter(organisation=organisation, code__iexact=code).first()
            if code
            else None
        )
        try:
            if existing is None:
                item = item_services.create_item(
                    organisation=organisation,
                    user=job.user,
                    code=code,
                    attributes=raw_attributes,
                    **fields,
                )
            else:
                require_update(job.user, "inventory.change_item", "code")
                if raw_attributes:
                    # Les attributs importés complètent ceux de l'article.
                    known = {a.code for a in effective_attributes(fields["category"])}
                    fields["attributes"] = {
                        **{k: v for k, v in existing.attributes.items() if k in known},
                        **raw_attributes,
                    }
                item = item_services.update_item(existing, user=job.user, **fields)
        except ValidationError as error:
            raise _row_error(error) from error
        self._references(item, values, organisation, job.user)
