"""Import des nomenclatures : un article installé sur une machine ou un composant."""

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.assets.models import Asset, BomLine, BomSource
from apps.assets.services import bom
from apps.assets.services.bom_import import parse_quantity
from apps.common.exceptions import BusinessRuleError
from apps.core.importers import ImportColumn, Importer, RowError, require_update
from apps.core.importers.helpers import site_by_code
from apps.inventory.models import Item

# Champs des services → colonnes du fichier.
COLUMNS = {"item": "item", "installed_quantity": "quantity", "position_ref": "position_ref"}


class BomImporter(Importer):
    resource = "bom"
    label = gettext_lazy("Nomenclatures")
    permission = "assets.add_bomline"
    columns = [
        ImportColumn(
            "site", gettext_lazy("Site"), required=True, help=gettext_lazy("Code du site.")
        ),
        ImportColumn("asset", gettext_lazy("Machine ou composant (code)"), required=True),
        ImportColumn("item", gettext_lazy("Article (code)"), required=True),
        ImportColumn("quantity", gettext_lazy("Quantité installée"), required=True),
        ImportColumn(
            "position_ref",
            gettext_lazy("Repère"),
            help=gettext_lazy("Même article et même repère : la quantité est mise à jour."),
        ),
        ImportColumn("notes", gettext_lazy("Remarques")),
    ]

    def example(self) -> dict[str, str]:
        return {
            "site": "SFX",
            "asset": "PR-400",
            "item": "MEC-ROU-00011",
            "quantity": "4",
            "position_ref": "A-12",
        }

    def import_row(self, values: dict[str, str], *, job) -> None:
        organisation = job.organisation
        site = site_by_code(organisation, values["site"])
        code = values["asset"].strip()
        node = Asset.objects.filter(site=site, code__iexact=code).first()
        if node is None:
            raise RowError("asset", _("Machine ou composant inconnu : %(code)s.") % {"code": code})
        item_code = values["item"].strip()
        item = Item.objects.filter(organisation=organisation, code__iexact=item_code).first()
        if item is None:
            raise RowError("item", _("Article inconnu : %(code)s.") % {"code": item_code})
        quantity = parse_quantity(values["quantity"])
        if quantity is None:
            raise RowError("quantity", _("La quantité installée doit être positive."))
        position = values.get("position_ref", "").strip()
        notes = values.get("notes", "").strip()
        existing = BomLine.objects.filter(
            asset=node, item=item, position_ref__iexact=position
        ).first()
        try:
            if existing is None:
                bom.add_line(
                    node,
                    item=item,
                    installed_quantity=quantity,
                    position_ref=position,
                    source=BomSource.IMPORT,
                    notes=notes,
                    user=job.user,
                )
            else:
                require_update(job.user, "assets.change_bomline", "asset")
                changes = {"installed_quantity": quantity}
                if notes:
                    changes["notes"] = notes
                bom.update_line(existing, user=job.user, **changes)
        except BusinessRuleError as error:
            raise RowError("asset", error.message) from error
        except ValidationError as error:
            field, messages = next(iter(error.message_dict.items()))
            raise RowError(COLUMNS.get(field, ""), messages[0]) from error
