"""Import des emplacements (enregistré par `assets`, n'appelle que les services de `locations`)."""

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.core.importers import ImportColumn, Importer, RowError
from apps.core.importers.helpers import as_row_error, choice, parse_int, site_by_code
from apps.locations import services
from apps.locations.models import Location, LocationType


class LocationsImporter(Importer):
    resource = "locations"
    label = gettext_lazy("Emplacements")
    permission = "locations.add_location"
    columns = [
        ImportColumn(
            "site", gettext_lazy("Site"), required=True, help=gettext_lazy("Code du site.")
        ),
        ImportColumn("code", gettext_lazy("Code"), required=True),
        ImportColumn("name", gettext_lazy("Désignation"), required=True),
        ImportColumn(
            "location_type",
            gettext_lazy("Type"),
            required=True,
            help=gettext_lazy("Bâtiment, Niveau, Zone ou atelier, Ligne, Poste ou Autre."),
        ),
        ImportColumn(
            "parent",
            gettext_lazy("Parent"),
            help=gettext_lazy(
                "Code d'un emplacement du même site, présent ou plus haut dans le fichier."
            ),
        ),
        ImportColumn(
            "floor_number", gettext_lazy("N° d'étage"), help=gettext_lazy("Niveaux : -1, 0, 1…")
        ),
        ImportColumn("description", gettext_lazy("Description")),
    ]

    def example(self) -> dict[str, str]:
        return {
            "site": "SFX",
            "code": "BAT-D",
            "name": "Bâtiment D — Logistique",
            "location_type": "Bâtiment",
        }

    def import_row(self, values: dict[str, str], *, job) -> None:
        site = site_by_code(job.organisation, values["site"])
        location_type = choice(values["location_type"], LocationType.choices, "location_type")
        parent = None
        if values.get("parent", "").strip():
            parent = Location.objects.filter(
                site=site, code__iexact=values["parent"].strip()
            ).first()
            if parent is None:
                raise RowError(
                    "parent", _("Parent inconnu : %(code)s.") % {"code": values["parent"]}
                )
        fields = {
            "name": values["name"],
            "location_type": location_type,
            "floor_number": parse_int(values.get("floor_number", ""), "floor_number"),
            "description": values.get("description", ""),
        }
        existing = Location.objects.filter(site=site, code__iexact=values["code"].strip()).first()
        try:
            if existing is None:
                services.create_location(
                    site=site, parent=parent, code=values["code"], user=job.user, **fields
                )
                return
            services.update_location(existing, user=job.user, **fields)
            if existing.parent_id != (parent.pk if parent else None):
                services.move_location(existing, parent, user=job.user)
        except ValidationError as error:
            raise as_row_error(error, {column.key for column in self.columns}) from error
