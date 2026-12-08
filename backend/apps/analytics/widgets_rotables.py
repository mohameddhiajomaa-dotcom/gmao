"""Widget d'accueil des rotables (lot 20.2, E75), au format commun des widgets : réparations en
cours, les plus en retard d'abord, et unités déposées qui attendent d'être envoyées."""

from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.analytics import widgets as base
from apps.analytics.widgets_supply import _item, _moment
from apps.inventory.models import SerialState, SerialUnit
from apps.work.models import ComponentRepair, RepairStatus, RepairType

VIEW_REPAIR = "work.view_componentrepair"


def rotable_repairs(user, filters) -> dict:
    today = timezone.localdate()
    site_ids = base._site_ids(user, VIEW_REPAIR, filters)
    rows = (
        ComponentRepair.objects.filter(status=RepairStatus.IN_REPAIR, site_id__in=site_ids)
        .select_related("serial_unit__item", "repairer")
        .order_by(F("expected_return_on").asc(nulls_last=True), "sent_at")
    )
    items = []
    for repair in rows[: base.LIMIT]:
        unit = repair.serial_unit
        who = repair.repairer.name if repair.repair_type == RepairType.EXTERNAL else _("Interne")
        late = bool(repair.expected_return_on and repair.expected_return_on < today)
        items.append(
            _item(
                unit.pk,
                "serial_unit",
                unit.serial_number,
                unit.item.name,
                f"{repair.code} · {who}",
                date=_moment(repair.expected_return_on, user),
                overdue=late,
            )
        )
    late = rows.filter(expected_return_on__lt=today).count()
    total = rows.count()
    waiting = SerialUnit.objects.filter(state=SerialState.REMOVED, site_id__in=site_ids).count()
    values = [
        base._value("late", _("En retard"), late),
        base._value("in_repair", _("En réparation"), total),
        base._value("to_send", _("À envoyer"), waiting),
    ]
    return base._result("rotable_repairs", total, items, values)
