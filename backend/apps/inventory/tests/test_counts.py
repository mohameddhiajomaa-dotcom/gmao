"""Inventaires (lot 11.2) : création (tournant, annuel, à la demande), ajustement d'inventaire."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import Bin, ItemClassification, ItemStock
from apps.inventory.services import categories, counts, items, stock

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def misc(org, mechanical):
    return categories.create_category(
        organisation=org, parent=mechanical, code="DIV", name="Divers"
    )


@pytest.fixture
def make_item(org, misc, pce):
    def make(name, category=None, **fields):
        return items.create_item(
            organisation=org,
            category=category or misc,
            stock_unit=pce,
            name=name,
            reference_cost=D("2.000"),
            **fields,
        )

    return make


def classify(item, importance="C", segment="C-Z-N", days=None, fsn="N"):
    return ItemClassification.objects.create(
        item=item,
        importance=importance,
        xyz=segment.split("-")[1],
        fsn=fsn,
        segment=segment,
        proposed_count_days=days,
        computed_at=timezone.now(),
    )


def stocked(item, warehouse, qty=10, counted_days_ago=None):
    if qty:
        stock.receive(item, warehouse, D(qty), D("2"), user=None)
    line = stock.line_for(item, warehouse)
    if counted_days_ago is not None:
        ItemStock.objects.filter(pk=line.pk).update(
            last_counted_on=timezone.localdate() - timedelta(days=counted_days_ago)
        )
    return line


def items_of(count):
    return sorted(line.item_stock.item.name for line in count.lines.all())


# Lignes dues (inventaire tournant)


def test_cycle_count_uses_each_item_frequency(make_item, store):
    due = make_item("Dû à 30 jours")
    classify(due, "A", "A-X-F", days=30)
    stocked(due, store, counted_days_ago=40)
    forced = make_item("Forcé à 90 jours", count_frequency_days=90)
    classify(forced, "A", "A-X-F", days=30)
    stocked(forced, store, counted_days_ago=40)
    never = make_item("Jamais compté")
    stocked(never, store)
    names = sorted(line.item.name for line in counts.due_lines(store))
    assert names == ["Dû à 30 jours", "Jamais compté"]


def test_cycle_count_is_limited_and_most_overdue_first(admin, make_item, store):
    for name, days_ago in (("Retard 20", 50), ("Jamais", None), ("Retard 100", 130)):
        item = make_item(name, count_frequency_days=30)
        stocked(item, store, counted_days_ago=days_ago)
    count = counts.create_count(store, user=admin, mode="CYCLE", limit=2)
    assert count.mode == "CYCLE" and count.status == "DRAFT"
    assert items_of(count) == ["Jamais", "Retard 100"]


def test_annual_count_takes_every_line(admin, make_item, store):
    stocked(make_item("Avec stock"), store, counted_days_ago=1)
    stocked(make_item("Sans stock"), store, qty=0, counted_days_ago=1)
    count = counts.create_count(store, user=admin, mode="ANNUAL")
    assert items_of(count) == ["Avec stock", "Sans stock"]


# Sélection à la demande


def test_on_demand_by_items(admin, make_item, store):
    chosen = make_item("Choisi")
    stocked(chosen, store)
    stocked(make_item("Autre"), store)
    count = counts.create_count(
        store, user=admin, mode="ON_DEMAND", selection={"items": [str(chosen.pk)]}
    )
    assert items_of(count) == ["Choisi"]
    assert count.selection == {"items": [str(chosen.pk)]}


def test_on_demand_by_category_includes_subcategories(admin, org, make_item, mechanical, store):
    stocked(make_item("Mécanique"), store)
    electrical = categories.create_category(
        organisation=org, code="ELE", name="Électrique", technical_family="ELECTRICAL"
    )
    cables = categories.create_category(
        organisation=org, parent=electrical, code="CAB", name="Câbles"
    )
    stocked(make_item("Câble", category=cables), store)
    count = counts.create_count(
        store, user=admin, mode="ON_DEMAND", selection={"categories": [str(mechanical.pk)]}
    )
    assert items_of(count) == ["Mécanique"]


def test_on_demand_by_bins(admin, make_item, store):
    shelf = Bin.objects.create(warehouse=store, aisle="A", rack="01", code="A-01")
    on_shelf = stocked(make_item("Rangé en A-01"), store)
    ItemStock.objects.filter(pk=on_shelf.pk).update(default_bin=shelf)
    stocked(make_item("Ailleurs"), store)
    count = counts.create_count(
        store, user=admin, mode="ON_DEMAND", selection={"bins": [str(shelf.pk)]}
    )
    assert items_of(count) == ["Rangé en A-01"]


def test_on_demand_by_class_and_segment(admin, make_item, store):
    for name, importance, segment, fsn in (
        ("A régulier", "A", "A-X-F", "F"),
        ("A erratique", "A", "A-Z-S", "S"),
        ("C dormant", "C", "C-Z-N", "N"),
    ):
        item = make_item(name)
        classify(item, importance, segment, fsn=fsn)
        stocked(item, store)
    by_class = counts.select_lines(store, importance=["A"])
    assert sorted(line.item.name for line in by_class) == ["A erratique", "A régulier"]
    combined = counts.select_lines(store, importance=["A"], segments=["A-X-F", "C-Z-N"])
    assert [line.item.name for line in combined] == ["A régulier"]
    assert [line.item.name for line in counts.select_lines(store, fsn=["N"])] == ["C dormant"]


def test_a_line_already_in_an_open_count_is_skipped(admin, make_item, store):
    first = make_item("Déjà en cours")
    stocked(first, store)
    stocked(make_item("Libre"), store)
    counts.create_count(store, user=admin, mode="ON_DEMAND", selection={"items": [str(first.pk)]})
    annual = counts.create_count(store, user=admin, mode="ANNUAL")
    assert items_of(annual) == ["Libre"]
    assert [line.item.name for line in counts.due_lines(store)] == []


def test_lot_tracked_item_gets_one_line_per_lot(admin, grease, store):
    soon = timezone.localdate() + timedelta(days=60)
    later = timezone.localdate() + timedelta(days=200)
    stock.receive(grease, store, D(3), D("12"), user=None, lot_number="L1", expires_on=soon)
    stock.receive(grease, store, D(2), D("12"), user=None, lot_number="L2", expires_on=later)
    stock.receive(grease, store, D(1), D("12"), user=None, lot_number="L3", expires_on=later)
    stock.adjust(grease, store, D(-1), user=None, comment="casse", lot=grease.lots.get(number="L3"))
    count = counts.create_count(
        store, user=admin, mode="ON_DEMAND", selection={"items": [str(grease.pk)]}
    )
    assert sorted(line.lot.number for line in count.lines.all()) == ["L1", "L2"]


def test_nothing_to_count_is_refused(admin, make_item, store):
    with pytest.raises(BusinessRuleError) as error:
        counts.create_count(store, user=admin, mode="CYCLE")
    assert error.value.code == "nothing_to_count"
    other = make_item("Pas dans ce magasin")
    with pytest.raises(BusinessRuleError) as error:
        counts.create_count(
            store, user=admin, mode="ON_DEMAND", selection={"items": [str(other.pk)]}
        )
    assert error.value.code == "nothing_to_count"
    with pytest.raises(BusinessRuleError) as error:
        counts.create_count(store, user=admin, mode="ON_DEMAND", selection={})
    assert error.value.code == "empty_selection"


def test_one_open_annual_count_per_warehouse(admin, make_item, store):
    stocked(make_item("Un"), store)
    counts.create_count(store, user=admin, mode="ANNUAL")
    with pytest.raises(BusinessRuleError) as error:
        counts.create_count(store, user=admin, mode="ANNUAL")
    assert error.value.code == "already_open"


def test_code_is_numbered(admin, make_item, store):
    one, two = make_item("Un"), make_item("Deux")
    stocked(one, store)
    stocked(two, store)
    first = counts.create_count(
        store, user=admin, mode="ON_DEMAND", selection={"items": [str(one.pk)]}
    )
    second = counts.create_count(
        store, user=admin, mode="ON_DEMAND", selection={"items": [str(two.pk)]}
    )
    year = timezone.localdate().year
    assert first.code == f"INV-{year}-00001"
    assert second.code == f"INV-{year}-00002"


# Ajustement d'inventaire


def test_inventory_adjustment_may_go_below_reserved(make_item, store):
    item = make_item("Réservé")
    line = stocked(item, store, qty=10)
    ItemStock.objects.filter(pk=line.pk).update(qty_reserved=D(4))
    with pytest.raises(ValidationError):
        stock.adjust(item, store, D(-8), user=None, comment="écart")
    stock.adjust(item, store, D(-8), user=None, comment="Inventaire", allow_reserved=True)
    line.refresh_from_db()
    assert (line.qty_on_hand, line.qty_reserved) == (2, 4)


def test_inventory_adjustment_never_below_zero(make_item, store):
    item = make_item("Petit stock")
    stocked(item, store, qty=10)
    with pytest.raises(ValidationError):
        stock.adjust(item, store, D(-11), user=None, comment="Inventaire", allow_reserved=True)
    assert stock.line_for(item, store).qty_on_hand == 10


def test_inventory_adjustment_on_an_expired_lot(grease, store):
    stock.receive(
        grease,
        store,
        D(3),
        D("12"),
        user=None,
        lot_number="OLD",
        expires_on=timezone.localdate() + timedelta(days=5),
    )
    lot = grease.lots.get(number="OLD")
    type(lot).objects.filter(pk=lot.pk).update(expires_on=timezone.localdate() - timedelta(days=1))
    lot.refresh_from_db()
    stock.adjust(
        grease, store, D(-1), user=None, comment="Inventaire", lot=lot, allow_reserved=True
    )
    assert lot.stock_lines.get().quantity == 2


# Comptage à l'aveugle et validation (tâche 2)


@pytest.fixture
def ten(make_item, store):
    item = make_item("Dix en stock")
    stocked(item, store, qty=10)
    return item


def _count_of(admin, store, *items):
    return counts.create_count(
        store, user=admin, mode="ON_DEMAND", selection={"items": [str(i.pk) for i in items]}
    )


def test_counting_freezes_the_expected_quantity(admin, ten, store):
    count = _count_of(admin, store, ten)
    line = count.lines.get()
    assert line.expected_qty is None
    counts.record(line, counted_qty=D(8), user=admin)
    line.refresh_from_db()
    count.refresh_from_db()
    assert (line.expected_qty, line.counted_qty, line.variance) == (10, 8, -2)
    assert line.variance_value == D("-4.000")  # CUMP 2
    assert line.counted_by == admin and line.counted_at is not None
    assert count.status == "IN_PROGRESS"
    stock.receive(ten, store, D(5), D("2"), user=None)  # entrée après la saisie
    line.refresh_from_db()
    assert line.expected_qty == 10
    counts.record(line, counted_qty=D(15), user=admin)  # une nouvelle saisie remplace
    line.refresh_from_db()
    assert (line.expected_qty, line.counted_qty, line.variance) == (15, 15, 0)


def test_negative_count_is_refused(admin, ten, store):
    line = _count_of(admin, store, ten).lines.get()
    with pytest.raises(ValidationError):
        counts.record(line, counted_qty=D(-1), user=admin)


def test_a_movement_after_counting_does_not_change_the_variance(admin, ten, store, cost_center):
    count = _count_of(admin, store, ten)
    counts.record(count.lines.get(), counted_qty=D(8), user=admin)
    stock.issue(ten, store, D(2), user=None, cost_center=cost_center)
    counts.finish(count, user=admin)
    counts.validate(count, user=admin)
    line = count.lines.get()
    assert line.variance == -2
    assert stock.line_for(ten, store).qty_on_hand == 6


def test_validation_adjusts_variances_at_cump_and_dates_the_lines(admin, make_item, store):
    short, exact, extra = make_item("Manque"), make_item("Juste"), make_item("Surplus")
    for item in (short, exact, extra):
        stocked(item, store, qty=10)
    count = _count_of(admin, store, short, exact, extra)
    by_name = {line.item_stock.item.name: line for line in count.lines.all()}
    counts.record(by_name["Manque"], counted_qty=D(7), user=admin)
    counts.record(by_name["Juste"], counted_qty=D(10), user=admin)
    counts.record(by_name["Surplus"], counted_qty=D("12.5"), user=admin)
    counts.finish(count, user=admin)
    counts.validate(count, user=admin, comment="RAS")
    count.refresh_from_db()
    assert (count.status, count.validated_by, count.comment) == ("VALIDATED", admin, "RAS")
    lines = {line.item_stock.item.name: line for line in count.lines.all()}
    assert lines["Juste"].adjustment is None
    minus, plus = lines["Manque"].adjustment, lines["Surplus"].adjustment
    assert (minus.movement_type, minus.quantity, minus.unit_cost) == ("ADJUSTMENT", -3, D(2))
    assert (plus.quantity, plus.comment) == (D("2.5"), f"Inventaire {count.code}")
    today = timezone.localdate()
    for line in lines.values():
        line.item_stock.refresh_from_db()
        assert line.item_stock.last_counted_on == today
    assert stock.line_for(short, store).qty_on_hand == 7
    assert stock.line_for(extra, store).qty_on_hand == D("12.5")


def test_lot_variance_adjusts_the_right_lot(admin, grease, store):
    later = timezone.localdate() + timedelta(days=200)
    stock.receive(grease, store, D(3), D("12"), user=None, lot_number="L1", expires_on=later)
    stock.receive(grease, store, D(4), D("12"), user=None, lot_number="L2", expires_on=later)
    count = _count_of(admin, store, grease)
    lines = {line.lot.number: line for line in count.lines.all()}
    counts.record(lines["L1"], counted_qty=D(3), user=admin)
    counts.record(lines["L2"], counted_qty=D(1), user=admin)
    counts.finish(count, user=admin)
    counts.validate(count, user=admin)
    quantities = {row.lot.number: row.quantity for row in stock.line_for(grease, store).lots.all()}
    assert quantities == {"L1": 3, "L2": 1}


def test_lot_line_without_lot_accepts_only_zero(admin, grease, store):
    stock.line_for(grease, store)  # suivi par lot, aucun lot en stock
    line = _count_of(admin, store, grease).lines.get()
    assert line.lot is None
    with pytest.raises(BusinessRuleError) as error:
        counts.record(line, counted_qty=D(2), user=admin)
    assert error.value.code == "lot_required"
    counts.record(line, counted_qty=D(0), user=admin)


def test_finish_needs_every_line_counted(admin, make_item, store):
    one, two = make_item("Un"), make_item("Deux")
    stocked(one, store)
    stocked(two, store)
    count = _count_of(admin, store, one, two)
    counts.record(count.lines.first(), counted_qty=D(10), user=admin)
    with pytest.raises(BusinessRuleError) as error:
        counts.finish(count, user=admin)
    assert error.value.code == "incomplete"
    with pytest.raises(BusinessRuleError) as error:
        counts.validate(count, user=admin)
    assert error.value.code == "not_counted"


def test_recount_resets_the_line(admin, ten, store):
    count = _count_of(admin, store, ten)
    line = count.lines.get()
    counts.record(line, counted_qty=D(8), user=admin)
    counts.finish(count, user=admin)
    counts.recount(line, user=admin)
    line.refresh_from_db()
    count.refresh_from_db()
    assert (line.counted_qty, line.expected_qty, line.variance) == (None, None, None)
    assert (count.status, count.counted_at) == ("IN_PROGRESS", None)


def test_a_validated_count_cannot_change(admin, ten, store):
    count = _count_of(admin, store, ten)
    line = count.lines.get()
    counts.record(line, counted_qty=D(9), user=admin)
    counts.finish(count, user=admin)
    counts.validate(count, user=admin)
    for action in (
        lambda: counts.record(line, counted_qty=D(10), user=admin),
        lambda: counts.recount(line, user=admin),
        lambda: counts.finish(count, user=admin),
        lambda: counts.validate(count, user=admin),
        lambda: counts.cancel(count, user=admin),
    ):
        with pytest.raises(BusinessRuleError):
            action()
    assert stock.line_for(ten, store).qty_on_hand == 9


def test_validation_is_all_or_nothing(admin, make_item, store, cost_center):
    fine, broken = make_item("Ajustable"), make_item("Plus rien")
    stocked(fine, store, qty=10)
    stocked(broken, store, qty=10)
    count = _count_of(admin, store, fine, broken)
    lines = {line.item_stock.item.name: line for line in count.lines.all()}
    counts.record(lines["Ajustable"], counted_qty=D(12), user=admin)
    counts.record(lines["Plus rien"], counted_qty=D(2), user=admin)  # écart -8
    stock.issue(broken, store, D(10), user=None, cost_center=cost_center)  # plus rien en stock
    counts.finish(count, user=admin)
    with pytest.raises(ValidationError):
        counts.validate(count, user=admin)
    count.refresh_from_db()
    assert count.status == "COUNTED"
    assert stock.line_for(fine, store).qty_on_hand == 10
    assert not count.lines.filter(adjustment__isnull=False).exists()


def test_cancel_frees_the_lines(admin, ten, store):
    count = _count_of(admin, store, ten)
    counts.cancel(count, user=admin)
    count.refresh_from_db()
    assert count.status == "CANCELLED"
    assert [line.item.name for line in counts.due_lines(store)] == ["Dix en stock"]
