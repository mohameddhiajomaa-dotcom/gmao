"""Widgets sur mesure (bloc 4.1, E67) : calcul et validation."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.analytics import custom
from apps.analytics.models import CustomWidget
from apps.work.models import WorkOrder

pytestmark = pytest.mark.django_db


def widget(org, admin, **fields):
    fields.setdefault("name", "Essai")
    fields.setdefault("resource", "work_orders")
    fields.setdefault("display", "COUNT")
    return CustomWidget(organisation=org, owner=admin, **fields)


@pytest.fixture
def orders(make_work_order, machine, make_machine):
    other = make_machine("M2")
    first = make_work_order(machine, state="APPROVED")
    second = make_work_order(machine, state="APPROVED")
    third = make_work_order(other, state="CLOSED")
    WorkOrder.objects.filter(pk=first.pk).update(priority=1, estimated_hours=Decimal("2.5"))
    WorkOrder.objects.filter(pk=second.pk).update(priority=1, estimated_hours=Decimal("1.5"))
    WorkOrder.objects.filter(pk=third.pk).update(priority=3, estimated_hours=None)
    return first, second, third


def test_count_and_sum_with_a_filter(org, admin, orders):
    where = {"op": "and", "rules": [{"field": "priority", "operator": "in", "value": ["1"]}]}
    assert custom.compute(widget(org, admin, where=where), admin)["total"] == 2
    summed = widget(org, admin, where=where, measure="SUM", measure_field="estimated_hours")
    assert custom.compute(summed, admin)["total"] == 4.0
    nothing = {"op": "and", "rules": [{"field": "priority", "operator": "in", "value": ["5"]}]}
    empty = widget(org, admin, where=nothing, measure="SUM", measure_field="estimated_hours")
    assert custom.compute(empty, admin)["total"] == 0.0


def test_breakdown_with_empty_value(org, admin, orders):
    data = custom.compute(widget(org, admin, display="BREAKDOWN", group_by="team"), admin)
    assert data["values"] == [{"key": "", "label": "(vide)", "value": 3.0}]
    by_priority = custom.compute(
        widget(org, admin, display="BREAKDOWN", group_by="priority"), admin
    )
    assert [(row["label"], row["value"]) for row in by_priority["values"]] == [
        ("P1", 2.0),
        ("P3", 1.0),
    ]


def test_trend_over_months(org, admin, orders):
    first, _second, _third = orders
    WorkOrder.objects.filter(pk=first.pk).update(created_at=timezone.now() - timedelta(days=62))
    data = custom.compute(
        widget(org, admin, display="TREND", date_field="created_at", months=6), admin
    )
    assert len(data["series"]) == 6
    assert sum(point["value"] for point in data["series"]) == 3.0
    assert data["series"][-1]["value"] == 2.0


def test_list_and_scope(org, admin, orders, make_member, other_site, make_machine):
    data = custom.compute(widget(org, admin, display="LIST"), admin)
    assert len(data["items"]) == 3
    assert data["items"][0]["link"] == "work_order"
    # Un utilisateur d'un autre site ne voit pas ces OT, même sur un widget partagé.
    outsider = make_member("maintenance_manager", other_site)
    assert custom.compute(widget(org, admin, is_shared=True), outsider)["total"] == 0


def test_validation(admin):
    with pytest.raises(ValidationError) as error:
        custom.validate(
            {"resource": "work_orders", "display": "BREAKDOWN", "group_by": "title"}, admin
        )
    assert "group_by" in error.value.message_dict
    with pytest.raises(ValidationError):
        custom.validate({"resource": "nope", "display": "COUNT"}, admin)
    with pytest.raises(ValidationError):
        custom.validate(
            {"resource": "work_orders", "display": "COUNT", "measure": "SUM", "measure_field": "x"},
            admin,
        )
    clean = custom.validate({"resource": "stock", "display": "COUNT"}, admin)
    assert clean["where"] == {"op": "and", "rules": []}
