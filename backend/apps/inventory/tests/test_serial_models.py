"""Modèles des unités sérialisées (lot 20.1)."""

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.assets.models import MountingHistory
from apps.inventory.models import SerialState, SerialUnit, SerialUnitEvent

pytestmark = pytest.mark.django_db


def test_serial_number_unique_per_item_case_insensitive(motor, store):
    SerialUnit.objects.create(item=motor, serial_number="SN-001", warehouse=store)
    with pytest.raises(IntegrityError), transaction.atomic():
        SerialUnit.objects.create(item=motor, serial_number="sn-001", warehouse=store)


def test_warehouse_only_when_in_stock(motor, store):
    with pytest.raises(IntegrityError), transaction.atomic():
        SerialUnit.objects.create(item=motor, serial_number="A", state=SerialState.IN_STOCK)
    with pytest.raises(IntegrityError), transaction.atomic():
        SerialUnit.objects.create(
            item=motor, serial_number="B", state=SerialState.MOUNTED, warehouse=store
        )
    SerialUnit.objects.create(item=motor, serial_number="C", state=SerialState.MOUNTED)


def test_event_is_immutable(motor, store):
    unit = SerialUnit.objects.create(item=motor, serial_number="SN-1", warehouse=store)
    event = SerialUnitEvent.objects.create(
        unit=unit, event_type="RECEIVED", at=timezone.now(), to_state="IN_STOCK"
    )
    with pytest.raises(ValueError):
        event.save()
    with pytest.raises(ValueError):
        event.delete()


def test_one_open_mounting_per_unit(motor, machine):
    from apps.assets.services import assets, classes

    kind = classes.create_class(
        organisation=machine.site.organisation, kind="COMPONENT_TYPE", code="MOT", name="Moteur"
    )
    first, second = (
        assets.create_asset(
            site=machine.site,
            node_type="COMPONENT",
            parent=machine,
            asset_class=kind,
            code=f"PR-400-M{rank}",
            name=f"Moteur {rank}",
        )
        for rank in (1, 2)
    )
    unit = SerialUnit.objects.create(item=motor, serial_number="SN-9", state=SerialState.MOUNTED)
    MountingHistory.objects.create(asset=first, machine=machine, item=motor, serial_unit=unit)
    with pytest.raises(IntegrityError), transaction.atomic():
        MountingHistory.objects.create(asset=second, machine=machine, item=motor, serial_unit=unit)
