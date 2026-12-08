"""Moteur de filtres sur mesure (bloc 6.3, E62) : arbre ET / OU de règles typées → `Q`."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError

from apps.assets.models import Asset
from apps.common import conditions as c
from apps.people.models import Team
from apps.work.models import WorkOrder

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")
NOW = datetime(2026, 11, 18, 10, tzinfo=TUNIS)

SCHEMA = c.Schema(
    "test_work_orders",
    [
        c.Field("team", "Équipe", "OT", "ref", lookup="team"),
        c.Field(
            "priority",
            "Priorité",
            "OT",
            "choice",
            lookup="priority",
            choices=[(str(n), f"P{n}") for n in range(1, 6)],
        ),
        c.Field("title", "Titre", "OT", "text", lookup="title"),
        c.Field("hours", "Heures estimées", "OT", "number", lookup="estimated_hours"),
        c.Field("due", "Échéance", "OT", "datetime", lookup="due_date"),
        c.Field("pm_due", "Échéance préventive", "OT", "date", lookup="pm_due_date"),
        c.Field("stopped", "Arrêt de production", "OT", "bool", lookup="production_stopped"),
        c.Field(
            "asset",
            "Machine",
            "Machine",
            "tree",
            tree_paths=("asset__path",),
            options=lambda ctx, search: Asset.objects.all(),
        ),
        c.Field("employee", "Intervenant", "OT", "ref", lookup="assignments__employee", many=True),
    ],
)


def ctx(user=None):
    return c.Context(user=user, site_id=None, now=NOW, zone=TUNIS)


def run(tree):
    q, distinct = c.build_q(SCHEMA, tree, ctx())
    rows = WorkOrder.objects.filter(q)
    return rows.distinct() if distinct else rows


def rule(field, operator, value=None):
    return {"field": field, "operator": operator, "value": value}


def tree(*rules, op="and"):
    return {"op": op, "rules": list(rules)}


@pytest.fixture
def teams(site):
    a = Team.objects.create(site=site, code="A", name="Équipe A")
    b = Team.objects.create(site=site, code="B", name="Équipe B")
    return a, b


@pytest.fixture
def orders(make_wo, teams):
    a, b = teams
    return [
        make_wo(title="Fuite vérin", team=a, priority=1, estimated_hours=Decimal(2)),
        make_wo(title="Graissage", team=b, priority=3, estimated_hours=Decimal(5)),
        make_wo(title="Bruit moteur", priority=2, estimated_hours=Decimal(8)),
    ]


def test_in_and_not_in_keeps_nulls(orders, teams):
    a, _b = teams
    assert run(tree(rule("team", "in", [str(a.pk)]))).count() == 1
    kept = run(tree(rule("team", "not_in", [str(a.pk)])))
    assert {row.title for row in kept} == {"Graissage", "Bruit moteur"}
    assert run(tree(rule("team", "empty"))).get().title == "Bruit moteur"


def test_or_group(orders, teams):
    _a, b = teams
    rows = run(tree(rule("priority", "in", ["1"]), rule("team", "in", [str(b.pk)]), op="or"))
    assert {row.title for row in rows} == {"Fuite vérin", "Graissage"}


def test_nested_and_or(orders, teams):
    a, b = teams
    rows = run(
        tree(
            rule("hours", "gte", "2"),
            tree(rule("team", "in", [str(a.pk)]), rule("team", "in", [str(b.pk)]), op="or"),
        )
    )
    assert rows.count() == 2


def test_nested_depth_limit():
    deep = tree(tree(tree(tree(rule("stopped", "is_true")))))
    with pytest.raises(ValidationError):
        c.build_q(SCHEMA, deep, ctx())


def test_rule_limit():
    with pytest.raises(ValidationError):
        c.build_q(SCHEMA, tree(*[rule("stopped", "is_true")] * 41), ctx())


def test_unknown_field_and_operator():
    with pytest.raises(ValidationError):
        c.build_q(SCHEMA, tree(rule("nope", "in", [])), ctx())
    with pytest.raises(ValidationError):
        c.build_q(SCHEMA, tree(rule("team", "contains", "x")), ctx())
    with pytest.raises(ValidationError):
        c.build_q(SCHEMA, {"op": "xor", "rules": []}, ctx())


def test_bad_values():
    with pytest.raises(ValidationError):
        c.build_q(SCHEMA, tree(rule("team", "in", ["pas-un-uuid"])), ctx())
    with pytest.raises(ValidationError):
        c.build_q(SCHEMA, tree(rule("hours", "gt", "beaucoup")), ctx())
    with pytest.raises(ValidationError):
        c.build_q(SCHEMA, tree(rule("priority", "in", ["9"])), ctx())
    with pytest.raises(ValidationError):
        c.build_q(SCHEMA, tree(rule("due", "between", ["2026-11-01"])), ctx())


def test_tree_in_machine_includes_components(make_wo, machine, component):
    make_wo(title="Sur la machine", asset=machine)
    make_wo(title="Sur le moteur", asset=component)
    rows = run(tree(rule("asset", "in_tree", [str(machine.pk)])))
    assert rows.count() == 2
    assert run(tree(rule("asset", "in_tree", [str(component.pk)]))).get().title == "Sur le moteur"
    assert run(tree(rule("asset", "not_in_tree", [str(component.pk)]))).get().title == (
        "Sur la machine"
    )


def test_datetime_next_days_past_and_on(orders):
    soon, late, far = orders
    WorkOrder.objects.filter(pk=soon.pk).update(due_date=NOW + timedelta(days=2))
    WorkOrder.objects.filter(pk=late.pk).update(due_date=NOW - timedelta(days=1))
    WorkOrder.objects.filter(pk=far.pk).update(due_date=NOW + timedelta(days=30))
    assert run(tree(rule("due", "next_days", 7))).get().pk == soon.pk
    assert run(tree(rule("due", "past"))).get().pk == late.pk
    assert run(tree(rule("due", "last_days", 3))).get().pk == late.pk
    assert run(tree(rule("due", "on", "2026-11-20"))).get().pk == soon.pk


def test_date_between_inclusive(orders):
    first, second, _third = orders
    WorkOrder.objects.filter(pk=first.pk).update(pm_due_date=date(2026, 11, 23))
    WorkOrder.objects.filter(pk=second.pk).update(pm_due_date=date(2026, 11, 29))
    rows = run(tree(rule("pm_due", "between", ["2026-11-23", "2026-11-29"])))
    assert rows.count() == 2
    assert run(tree(rule("pm_due", "before", "2026-11-24"))).get().pk == first.pk


def test_number_between_and_text(orders):
    assert run(tree(rule("hours", "between", ["2", "5"]))).count() == 2
    assert run(tree(rule("title", "contains", "vérin"))).get().title == "Fuite vérin"
    assert run(tree(rule("title", "not_contains", "vérin"))).count() == 2
    assert run(tree(rule("title", "starts", "grais"))).get().title == "Graissage"


def test_many_relation_asks_for_distinct(orders):
    _q, distinct = c.build_q(SCHEMA, tree(rule("employee", "empty")), ctx())
    assert distinct is True
    _q, distinct = c.build_q(SCHEMA, tree(rule("team", "empty")), ctx())
    assert distinct is False


def test_empty_tree_and_empty_group_are_noop(orders):
    assert run(tree()).count() == 3
    assert run(tree(tree(op="or"))).count() == 3


def test_parse_where():
    assert c.parse_where('{"op": "and", "rules": []}') == {"op": "and", "rules": []}
    with pytest.raises(ValidationError):
        c.parse_where("{pas du json")
    with pytest.raises(ValidationError):
        c.parse_where("[1, 2]")


def test_registry():
    c.register(SCHEMA)
    assert c.get_schema("test_work_orders") is SCHEMA
    with pytest.raises(KeyError):
        c.get_schema("inconnu")
    assert c.OPERATORS["ref"] == ["in", "not_in", "empty", "not_empty"]
