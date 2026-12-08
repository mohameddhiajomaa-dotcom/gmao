"""Classification multicritère des articles, XYZ, FSN et segments (lot 11.1, tâche 2)."""

from datetime import date, datetime, time
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core.models import Company, LookupValue
from apps.inventory.models import ItemClassification
from apps.inventory.services import classification, items, references, stock

pytestmark = pytest.mark.django_db
D = Decimal
URL = "/api/v1/item-classifications/"


def _values(**overrides):
    row = {
        "code": "X",
        "consumed_value": D("0"),
        "criticality": "STANDARD",
        "is_strategic": False,
        "asset_criticality": None,
        "lead_time_days": None,
        "suppliers": 0,
        "substitution": "NONE",
        "monthly": [D("0")] * 12,
        "planned_share": D("0"),
    }
    row.update(overrides)
    return row


EQUAL = dict.fromkeys(classification.CRITERIA, 1 / 6)


def _moment(month_start: date, day: int = 10):
    return timezone.make_aware(datetime.combine(month_start.replace(day=day), time(9)))


@pytest.fixture
def make_part(org, bearings, pce):
    counter = iter(range(1, 100))

    def make(**fields):
        return items.create_item(
            organisation=org,
            category=bearings,
            stock_unit=pce,
            name=f"Pièce {next(counter)}",
            reference_cost=D("5.000"),
            **fields,
        )

    return make


@pytest.fixture
def make_supplier(org):
    counter = iter(range(1, 100))

    def make(status="APPROVED", days=(5, 2, 0)):
        number = next(counter)
        company = Company.objects.create(
            organisation=org,
            code=f"F{number}",
            name=f"Fournisseur {number}",
            types=["DISTRIBUTOR"],
            status=status,
            manufacturing_days=days[0],
            transport_days=days[1],
            customs_days=days[2],
        )
        company.refresh_from_db()
        return company

    return make


def _condition(item, supplier, *, rank=1, active=True, lead=None):
    from apps.purchasing.models import SupplierItem
    from apps.purchasing.services import conditions

    return conditions.save_supplier_item(
        SupplierItem(
            item=item,
            supplier=supplier,
            unit_price=D("10"),
            preference_rank=rank,
            is_active=active,
            lead_time_days=lead,
        ),
        user=None,
    )


# Calculs purs


def test_value_score_is_a_percentile_rank():
    values = {
        index: _values(code=f"P{index}", consumed_value=D(amount))
        for index, amount in enumerate(["0", "100", "200", "200", "400"])
    }
    scores = classification.criterion_scores(values)
    assert [scores[index]["VALUE"] for index in range(5)] == [
        D("0"),
        D("0.4"),  # part des articles de valeur inférieure ou égale
        D("0.8"),
        D("0.8"),
        D("1"),
    ]


def test_criticality_and_strategic_bonus():
    values = {
        1: _values(criticality="VITAL"),
        2: _values(criticality="IMPORTANT"),
        3: _values(criticality="STANDARD"),
        4: _values(criticality="STANDARD", is_strategic=True),
        5: _values(criticality="VITAL", is_strategic=True),
    }
    scores = classification.criterion_scores(values)
    assert [scores[key]["CRITICALITY"] for key in range(1, 6)] == [
        D("1"),
        D("0.6"),
        D("0.2"),
        D("0.4"),
        D("1"),
    ]


def test_weighted_score_on_a_known_case():
    weights = {
        "VALUE": 0.4,
        "CRITICALITY": 0.2,
        "ASSET_CRITICALITY": 0.1,
        "LEAD_TIME": 0.1,
        "SUPPLY_RISK": 0.1,
        "SUBSTITUTABILITY": 0.1,
    }
    values = {
        "top": _values(
            consumed_value=D("900"),
            criticality="VITAL",
            asset_criticality="A",
            lead_time_days=40,
            suppliers=0,
            substitution="NONE",
        ),
        "low": _values(
            consumed_value=D("0"),
            lead_time_days=10,
            suppliers=2,
            substitution="TOTAL",
        ),
    }
    result = classification.score_items(values, weights)
    assert result["top"][0] == D("1.0000")
    # 0,2 × 0,2 + 0,1 × (0 + 10/40 + 0,4 + 0) = 0,105
    assert result["low"][0] == D("0.1050")
    assert result["low"][1]["LEAD_TIME"] == D("0.25")
    assert result["low"][1]["SUPPLY_RISK"] == D("0.4")
    assert result["low"][1]["SUBSTITUTABILITY"] == D("0")


def test_scores_without_any_history_are_defined():
    result = classification.score_items({"only": _values()}, EQUAL)
    score, scores = result["only"]
    assert scores["VALUE"] == D("0") and scores["LEAD_TIME"] == D("0")
    assert scores["SUPPLY_RISK"] == D("1") and scores["SUBSTITUTABILITY"] == D("1")
    assert score == D("0.3667")


def test_importance_classes_by_percentile_with_stable_ties():
    rows = {
        "i1": (D("0.9"), D("10"), "P01"),
        "i2": (D("0.8"), D("50"), "P03"),
        "i3": (D("0.8"), D("50"), "P02"),  # même note et même valeur : départage par le code
        "i4": (D("0.8"), D("60"), "P04"),  # même note, plus de valeur : passe devant
        "i5": (D("0.5"), D("0"), "P05"),
        "i6": (D("0.4"), D("0"), "P06"),
        "i7": (D("0.3"), D("0"), "P07"),
        "i8": (D("0.2"), D("0"), "P08"),
        "i9": (D("0.1"), D("0"), "P09"),
        "i10": (D("0.0"), D("0"), "P10"),
    }
    classes = classification.importance_classes(rows, classification.DEFAULT_SETTINGS)
    assert [key for key, value in classes.items() if value == "A"] == ["i1", "i4"]
    assert sorted(key for key, value in classes.items() if value == "B") == ["i2", "i3", "i5"]
    assert sum(1 for value in classes.values() if value == "C") == 5
    assert classification.importance_classes(rows, classification.DEFAULT_SETTINGS) == classes


def test_xyz_by_coefficient_of_variation():
    assert classification.xyz([D("10")] * 12) == "X"
    assert classification.xyz([D("5"), D("15")] * 6) == "X"  # CV 0,5
    assert classification.xyz([D("10"), D("0")] * 6) == "Y"  # CV 1
    assert classification.xyz([D("12")] + [D("0")] * 11) == "Z"
    assert classification.xyz([D("0")] * 12) == "Z"
    assert classification.variation([D("5"), D("15")] * 6) == D("0.5")
    assert classification.variation([D("0")] * 12) is None


def test_fsn_by_months_with_consumption():
    assert classification.fsn([D("1")] * 6 + [D("0")] * 6) == "F"
    assert classification.fsn([D("1")] * 5 + [D("0")] * 7) == "S"
    assert classification.fsn([D("0")] * 11 + [D("3")]) == "S"
    assert classification.fsn([D("0")] * 12) == "N"


# Données réelles


def test_consumption_by_month_from_issues_and_returns(make_part, store, admin, machine, work_order):
    part = make_part()
    today = timezone.localdate()
    months = classification.window(today)
    assert len(months) == 12 and months[-1] < today.replace(day=1)
    preventive = LookupValue.objects.get(
        organisation=machine.site.organisation, domain="wo_type", code="PREV"
    )
    from apps.work.services import orders

    planned = orders.create_work_order(
        user=admin, title="Graissage", wo_type=preventive, asset=machine
    )
    stock.receive(part, store, 100, "5", user=admin, performed_at=_moment(months[0], 1))
    link = {"user": admin, "asset": machine}
    stock.issue(part, store, 10, work_order=work_order, performed_at=_moment(months[-1]), **link)
    stock.issue(part, store, 4, work_order=work_order, performed_at=_moment(months[-2]), **link)
    stock.return_to_stock(
        part, store, 2, "5", work_order=work_order, performed_at=_moment(months[-2], 20), **link
    )
    stock.issue(part, store, 6, work_order=planned, performed_at=_moment(months[-3]), **link)
    stock.issue(part, store, 7, work_order=work_order, **link)  # mois en cours : hors fenêtre

    row = classification.criteria_values(part.organisation, today=today)[part.pk]
    assert row["monthly"][-3:] == [D("6"), D("2"), D("10")]
    assert sum(row["monthly"]) == D("18")
    assert row["consumed_value"] == D("90.000")
    assert row["planned_share"] == D("0.3")  # 6 sur 20 sorties


def test_asset_criticality_takes_the_most_critical_machine(make_part, site, machine):
    from apps.assets.services import assets, bom, classes

    part = make_part()
    motors = classes.create_class(
        organisation=site.organisation, kind="COMPONENT_TYPE", code="MOT", name="Moteur"
    )
    machine.criticality = "C"
    machine.save(update_fields=["criticality"])
    press = assets.create_asset(
        site=site,
        node_type="MACHINE",
        asset_class=machine.asset_class,
        code="PR-800",
        name="Presse 800 t",
        criticality="A",
    )
    motor = assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=press,
        asset_class=motors,
        code="PR-800-M1",
        name="Moteur",
    )
    bom.add_line(machine, item=part, installed_quantity=1)
    bom.add_line(motor, item=part, installed_quantity=2)  # composant d'une machine A
    unused = make_part()

    values = classification.criteria_values(part.organisation, today=timezone.localdate())
    assert values[part.pk]["asset_criticality"] == "A"
    assert values[unused.pk]["asset_criticality"] is None


def test_supply_risk_by_number_of_suppliers(make_part, make_supplier):
    part = make_part()
    _condition(part, make_supplier(days=(20, 5, 0)), rank=1, lead=30)
    _condition(part, make_supplier(status="BLOCKED"), rank=2)
    _condition(part, make_supplier(), rank=3, active=False)
    fallback = make_part()
    main = _condition(fallback, make_supplier(days=(6, 3, 1)), rank=1)
    main.lead_time_days = None
    main.save(update_fields=["lead_time_days"])

    values = classification.criteria_values(part.organisation, today=timezone.localdate())
    assert values[part.pk]["suppliers"] == 1
    assert values[part.pk]["lead_time_days"] == 30
    assert values[fallback.pk]["lead_time_days"] == 10  # délai total du tiers
    scores = classification.criterion_scores(values)
    assert scores[part.pk]["SUPPLY_RISK"] == D("0.8")


def test_substitutability_by_equivalents(make_part):
    part, partial, total, other = make_part(), make_part(), make_part(), make_part()
    references.add_equivalence(
        part, equivalent_item=partial, interchangeability="PARTIAL", conditions="Charge réduite"
    )
    references.add_equivalence(
        other, equivalent_item=total, interchangeability="TOTAL", two_way=True
    )
    one_way = make_part()
    references.add_equivalence(one_way, equivalent_item=part, interchangeability="TOTAL")

    values = classification.criteria_values(part.organisation, today=timezone.localdate())
    assert values[part.pk]["substitution"] == "PARTIAL"  # le sens unique vers lui ne compte pas
    assert values[total.pk]["substitution"] == "TOTAL"  # équivalence à double sens
    assert values[one_way.pk]["substitution"] == "TOTAL"
    scores = classification.criterion_scores(values)
    assert scores[part.pk]["SUBSTITUTABILITY"] == D("0.5")
    assert scores[total.pk]["SUBSTITUTABILITY"] == D("0")


@pytest.fixture
def critical_machine(machine):
    machine.criticality = "A"
    machine.save(update_fields=["criticality"])
    return machine


def test_item_without_history_is_c_z_n(make_part, critical_machine):
    from apps.assets.services import bom

    for _index in range(2):
        bom.add_line(critical_machine, item=make_part(criticality="VITAL"), installed_quantity=1)
    bare = make_part()

    counts = classification.classify(bare.organisation)
    row = ItemClassification.objects.get(item=bare)
    assert (row.importance, row.xyz, row.fsn, row.segment) == ("C", "Z", "N", "C-Z-N")
    assert row.scores["VALUE"] == 0 and row.score == D("0.3667")
    assert counts["items"] == 3 and counts["importance"] == {"A": 1, "B": 1, "C": 1}


def test_segment_code(make_part, store, admin, critical_machine, work_order):
    from apps.assets.services import bom

    regular = make_part(criticality="VITAL")
    bom.add_line(critical_machine, item=regular, installed_quantity=1)
    make_part()
    make_part()
    today = timezone.localdate()
    months = classification.window(today)
    stock.receive(regular, store, 200, "5", user=admin, performed_at=_moment(months[0], 1))
    for month in months:
        stock.issue(
            regular,
            store,
            10,
            user=admin,
            work_order=work_order,
            asset=critical_machine,
            performed_at=_moment(month),
        )

    classification.classify(regular.organisation, today=today)
    row = ItemClassification.objects.get(item=regular)
    assert row.segment == "A-X-F"
    assert row.values["consumed_value"] == "600.000"
    assert len(row.values["monthly"]) == 12


# API


def test_matrix_and_filters(
    api_client, make_member, make_part, store, admin, critical_machine, work_order
):
    from apps.assets.services import bom

    regular = make_part(criticality="VITAL")
    bom.add_line(critical_machine, item=regular, installed_quantity=1)
    for _index in range(4):
        make_part()
    months = classification.window(timezone.localdate())
    stock.receive(regular, store, 200, "5", user=admin, performed_at=_moment(months[0], 1))
    for month in months:
        stock.issue(
            regular,
            store,
            10,
            user=admin,
            work_order=work_order,
            asset=critical_machine,
            performed_at=_moment(month),
        )
    classification.classify(regular.organisation)

    api_client.force_authenticate(make_member("buyer"))
    body = api_client.get(URL, {"importance": "A", "xyz": "X"}).json()
    assert [row["item_code"] for row in body["results"]] == [regular.code]
    assert body["results"][0]["segment"] == "A-X-F"
    assert api_client.get(URL, {"fsn": "N"}).json()["count"] == 4
    assert api_client.get(URL, {"segment": "A-X-F"}).json()["count"] == 1
    assert api_client.get(URL, {"search": regular.code}).json()["count"] == 1

    matrix = api_client.get(URL + "matrix/").json()
    cell = next(c for c in matrix["cells"] if (c["importance"], c["xyz"]) == ("A", "X"))
    assert cell["items"] == 1 and D(cell["value"]) == D("600.000")
    assert len(matrix["cells"]) == 9
    assert {row["fsn"]: row["items"] for row in matrix["fsn"]} == {"F": 1, "S": 0, "N": 4}
    # Tuiles de synthèse (2026-11-16) : pièces par classe, à confirmer, par politique.
    assert sum(matrix["importance"].values()) == 5 and matrix["importance"]["A"] >= 1
    assert matrix["to_confirm"] == 5
    assert sum(matrix["policies"].values()) == 5
    classification.set_policy(regular, user=admin, supply_policy="CALENDAR")
    matrix = api_client.get(URL + "matrix/").json()
    assert matrix["to_confirm"] == 4 and matrix["policies"]["CALENDAR"] >= 1


def test_recompute_needs_change_rights(api_client, make_member, make_part):
    make_part()
    api_client.force_authenticate(make_member("technician"))
    assert api_client.post(URL + "recompute/").status_code == 403
    api_client.force_authenticate(make_member("storekeeper"))
    response = api_client.post(URL + "recompute/")
    assert response.status_code == 200, response.json()
    assert response.json()["items"] == 1
    assert ItemClassification.objects.count() == 1
