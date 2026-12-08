"""Import des relevés de compteurs (lot 15, SPEC 2.4 : relevés saisis ou importés)."""

from datetime import datetime, time

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.assets.models import Asset, Meter, ReadingSource
from apps.assets.services import meters
from apps.core.importers import ImportColumn, Importer, RowError
from apps.core.importers.helpers import as_row_error, parse_date, parse_decimal

TRUE = {"oui", "o", "1", "vrai", "x", "yes", "true"}


class MeterReadingsImporter(Importer):
    resource = "meter_readings"
    label = gettext_lazy("Relevés de compteurs")
    permission = "assets.change_asset"
    columns = [
        ImportColumn("asset", gettext_lazy("Machine ou composant (code)"), required=True),
        ImportColumn("meter", gettext_lazy("Compteur (code)"), required=True),
        ImportColumn("value", gettext_lazy("Valeur"), required=True),
        ImportColumn("read_on", gettext_lazy("Date du relevé"), required=True),
        ImportColumn(
            "is_reset", gettext_lazy("Remise à zéro"), help=gettext_lazy("« oui » si remplacé.")
        ),
    ]

    def example(self) -> dict[str, str]:
        return {"asset": "PR-400", "meter": "H", "value": "12500", "read_on": "15/11/2026"}

    @transaction.atomic
    def import_row(self, values: dict[str, str], *, job) -> None:
        code = values["asset"].strip()
        asset = Asset.objects.filter(site__organisation=job.organisation, code__iexact=code).first()
        if asset is None:
            raise RowError("asset", _("Machine ou composant inconnu : %(code)s.") % {"code": code})
        meter_code = values["meter"].strip()
        meter = Meter.objects.filter(asset=asset, code__iexact=meter_code).first()
        if meter is None:
            raise RowError("meter", _("Compteur inconnu : %(code)s.") % {"code": meter_code})
        value = parse_decimal(values["value"], "value")
        day = parse_date(values["read_on"], "read_on")
        read_at = datetime.combine(day, time(12), tzinfo=timezone.get_current_timezone())
        try:
            meters.add_reading(
                meter,
                value=value,
                read_at=min(read_at, timezone.now()),
                is_reset=(values.get("is_reset") or "").strip().lower() in TRUE,
                source=ReadingSource.IMPORT,
                actor=job.user,
            )
        except ValidationError as error:
            raise as_row_error(error, {"value", "read_on"}) from error
