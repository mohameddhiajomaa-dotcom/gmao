from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.analytics.services import costs, reliability
from apps.analytics.services.scope import Scope
from apps.assets.models import Asset
from apps.core.tests.factories import grant
from apps.work.models import TimeEntry, WorkOrder, WorkOrderAssignment, WorkOrderPart

from .conftest import TZ

pytestmark = pytest.mark.django_db
URL = "/api/v1/dashboard/widgets/"


def widget(api_client, user, code):
    api_client.force_authenticate(user)
    response = api_client.get(f"{URL}{code}/")
    assert response.status_code == 200, response.data
    return response.json()


def codes(body):
    return [item["code"] for item in body["items"]]


def values(body):
    return {row["key"]: row["value"] for row in body["values"]}


def set_fields(work_order, **fields):
    WorkOrder.objects.filter(pk=work_order.pk).update(**fields)
    work_order.refresh_from_db()
    return work_order


@pytest.fixture
def now():
    return timezone.now()


@pytest.fixture
def technician(make_member, make_employee, site):
    user = make_member("technician", site)
    return user, make_employee("M0001", "Amine", "Mansour", user=user)


@pytest.fixture
def trade(org):
    from apps.people.models import Trade

    return Trade.objects.create(organisation=org, code="MEC", name="Mécanique")


@pytest.fixture
def manager(make_member, site):
    return make_member("maintenance_manager", site)


def test_my_work_orders_only_mine(
    trade, api_client, technician, make_employee, machine, make_work_order, now
):
    user, me = technician
    other = make_employee("M0002", "Bilel", "Haddad")
    late = set_fields(
        make_work_order(machine, state="APPROVED"),
        lead_employee=me,
        due_date=now - timedelta(days=1),
    )
    soon = set_fields(
        make_work_order(machine, state="IN_PROGRESS"),
        lead_employee=me,
        due_date=now + timedelta(days=1),
    )
    set_fields(make_work_order(machine, state="APPROVED"), lead_employee=other)
    set_fields(make_work_order(machine, state="CLOSED"), lead_employee=me)
    planned = make_work_order(machine, state="PLANNED")
    WorkOrderAssignment.objects.create(
        work_order=planned, employee=me, trade=trade, planned_hours=Decimal(2)
    )

    body = widget(api_client, user, "my_work_orders")

    assert body["total"] == 3
    assert codes(body)[:2] == [late.code, soon.code]
    assert body["items"][0]["overdue"] is True
    assert body["items"][0]["kind"] == "work_order"
    assert body["items"][0]["state_label"]


def test_my_time_counts_this_week(api_client, technician, machine, make_work_order, now):
    user, me = technician
    work_order = make_work_order(machine, state="IN_PROGRESS")
    today = now.astimezone(TZ).date()
    monday = datetime.combine(today - timedelta(days=today.weekday()), time(0, 30), tzinfo=TZ)
    TimeEntry.objects.create(
        work_order=work_order,
        employee=me,
        started_at=monday,
        ended_at=monday + timedelta(hours=2),
        hours=Decimal(2),
    )
    before = monday - timedelta(days=3)
    TimeEntry.objects.create(
        work_order=work_order,
        employee=me,
        started_at=before,
        ended_at=before + timedelta(hours=3),
        hours=Decimal(3),
    )
    TimeEntry.objects.create(
        work_order=work_order, employee=me, started_at=now - timedelta(minutes=30)
    )

    body = widget(api_client, user, "my_time")

    assert values(body)["week_hours"] == 2.0
    assert codes(body) == [work_order.code]


def test_team_work_orders(
    api_client, make_member, make_employee, make_team, machine, make_work_order, now
):
    user = make_member("team_leader", machine.site)
    team = make_team("EQ1", make_employee("M0003", "Hichem", "Jlassi", user=user))
    today = set_fields(
        make_work_order(machine, state="APPROVED"),
        team=team,
        due_date=datetime.combine(now.astimezone(TZ).date(), time(23, 59), tzinfo=TZ),
        lead_employee=team.leader,
    )
    set_fields(
        make_work_order(machine, state="APPROVED"), team=team, due_date=now - timedelta(days=2)
    )
    make_work_order(machine, state="APPROVED")  # pas de son équipe

    body = widget(api_client, user, "team_work_orders")

    assert body["total"] == 2
    assert today.code in codes(body)
    assert values(body) == {"today": 1, "overdue": 1, "unassigned": 1}


def test_overdue_ignores_unreadable_sites(
    api_client, technician, machine, make_machine, other_site, make_work_order, now
):
    user, _me = technician
    mine = set_fields(make_work_order(machine, state="APPROVED"), due_date=now - timedelta(days=1))
    elsewhere = make_machine("S1", site=other_site, location=None)
    set_fields(make_work_order(elsewhere, state="APPROVED"), due_date=now - timedelta(days=1))
    set_fields(make_work_order(machine, state="CLOSED"), due_date=now - timedelta(days=1))
    assert codes(widget(api_client, user, "overdue_work_orders")) == [mine.code]


def test_pending_approvals_where_i_approve(
    api_client, manager, machine, make_machine, other_site, make_work_order
):
    grant(manager, "planner", other_site)  # lit les OT de SOU sans les approuver
    mine = make_work_order(machine, state="WAITING_APPROVAL")
    elsewhere = make_machine("S1", site=other_site, location=None)
    make_work_order(elsewhere, state="WAITING_APPROVAL")
    assert codes(widget(api_client, manager, "pending_approvals")) == [mine.code]


def test_requests_to_triage_urgent_first(
    api_client, manager, machine, make_machine, other_site, make_request, now
):
    normal = make_request(machine, now - timedelta(hours=5))
    urgent = make_request(machine, now - timedelta(hours=1))
    type(urgent).objects.filter(pk=urgent.pk).update(urgency="URGENT")
    make_request(make_machine("S1", site=other_site, location=None), now)
    assert codes(widget(api_client, manager, "requests_to_triage")) == [urgent.code, normal.code]


def test_my_requests_open_first(api_client, make_member, machine, make_request, now):
    user = make_member("requester", machine.site)
    done = make_request(machine, now - timedelta(days=1))
    type(done).objects.filter(pk=done.pk).update(requested_by=user, status="RESOLVED")
    open_ = make_request(machine, now - timedelta(days=3))
    type(open_).objects.filter(pk=open_.pk).update(requested_by=user)
    make_request(machine, now)  # d'un autre
    assert codes(widget(api_client, user, "my_requests")) == [open_.code, done.code]


def test_stopped_machines(api_client, manager, machine, make_machine, other_site):
    Asset.objects.filter(pk=machine.pk).update(
        status="BROKEN_DOWN", status_reason="DI-1 : bourrage"
    )
    elsewhere = make_machine("S1", site=other_site, location=None)
    Asset.objects.filter(pk=elsewhere.pk).update(status="BROKEN_DOWN")
    body = widget(api_client, manager, "stopped_machines")
    assert codes(body) == ["M1"]
    assert body["items"][0]["kind"] == "asset"
    assert body["items"][0]["detail"] == "DI-1 : bourrage"


def test_wo_by_status(api_client, manager, machine, make_work_order):
    make_work_order(machine, state="APPROVED")
    make_work_order(machine, state="APPROVED")
    make_work_order(machine, state="IN_PROGRESS")
    make_work_order(machine, state="CLOSED")
    counts = values(widget(api_client, manager, "wo_by_status"))
    assert counts == {"APPROVED": 2, "IN_PROGRESS": 1}


def test_unassigned_work_orders(api_client, manager, machine, make_work_order, make_employee):
    alone = make_work_order(machine, state="APPROVED")
    set_fields(
        make_work_order(machine, state="APPROVED"),
        lead_employee=make_employee("M0004", "Sami", "Ali"),
    )
    make_work_order(machine, state="IN_PROGRESS")
    assert codes(widget(api_client, manager, "unassigned_work_orders")) == [alone.code]


def test_backlog_counts_remaining_planned_hours(
    api_client, make_member, machine, make_work_order, make_employee, now
):
    user = make_member("planner", machine.site)
    set_fields(make_work_order(machine, state="APPROVED"), estimated_hours=Decimal(4))
    started = set_fields(make_work_order(machine, state="IN_PROGRESS"), estimated_hours=Decimal(6))
    TimeEntry.objects.create(
        work_order=started,
        employee=make_employee("M0005", "Ali", "Ben"),
        started_at=now - timedelta(hours=3),
        ended_at=now - timedelta(hours=1),
        hours=Decimal(2),
    )
    set_fields(make_work_order(machine, state="COMPLETED"), estimated_hours=Decimal(5))
    set_fields(make_work_order(machine, state="DRAFT"), estimated_hours=Decimal(7))
    assert values(widget(api_client, user, "backlog")) == {"hours": 8.0, "work_orders": 2}


def test_parts_to_prepare(api_client, make_member, machine, make_work_order):
    user = make_member("storekeeper", machine.site)
    approved = make_work_order(machine, state="APPROVED")
    WorkOrderPart.objects.create(
        work_order=approved,
        description="Joint torique",
        quantity_planned=Decimal(3),
        quantity_used=Decimal(1),
    )
    WorkOrderPart.objects.create(
        work_order=approved,
        description="Graisse",
        quantity_planned=Decimal(2),
        quantity_used=Decimal(2),
    )
    started = make_work_order(machine, state="IN_PROGRESS")
    WorkOrderPart.objects.create(
        work_order=started,
        description="Courroie",
        quantity_planned=Decimal(1),
        quantity_used=Decimal(0),
    )
    body = widget(api_client, user, "parts_to_prepare")
    assert body["total"] == 1
    assert body["items"][0]["title"] == "Joint torique"
    assert body["items"][0]["kind"] == "item"
    assert approved.code in body["items"][0]["detail"]


def test_site_kpis_match_the_indicators(api_client, manager, site, machine, make_work_order, now):
    make_work_order(
        machine, downtime=(now - timedelta(days=40), now - timedelta(days=40, hours=-2))
    )
    body = values(widget(api_client, manager, "site_kpis"))
    today = now.astimezone(TZ).date()
    first = today.replace(day=1)
    for _month in range(11):
        first = (first - timedelta(days=1)).replace(day=1)
    year = reliability.metrics(
        Scope(site_ids=(site.pk,), start=datetime.combine(first, time.min, tzinfo=TZ), end=now)
    )
    assert body["availability_12m"] == year["availability"]
    assert body["mtbf_12m"] == year["mtbf_hours"]
    assert body["mttr_12m"] == year["mttr_hours"] == 2.0


def test_month_costs(api_client, manager, site, machine, make_work_order, now):
    local = now.astimezone(TZ)
    this_month = datetime.combine(local.date().replace(day=1), time(8), tzinfo=TZ)
    last_month = this_month - timedelta(days=10)
    make_work_order(
        machine, started=this_month, ended=this_month + timedelta(hours=1), costs={"labor": "100"}
    )
    make_work_order(
        machine, started=last_month, ended=last_month + timedelta(hours=1), costs={"parts": "40"}
    )
    body = values(widget(api_client, manager, "month_costs"))
    assert body["total"] == 100.0
    assert body["total_previous"] == 40.0
    expected = costs.totals(
        Scope(
            site_ids=(site.pk,),
            start=datetime.combine(local.date().replace(day=1), time.min, tzinfo=TZ),
            end=now,
        )
    )
    assert body["labor"] == float(expected["labor"])


def test_top_machines_limited_to_five(
    api_client, make_member, machine, make_machine, make_work_order, now
):
    user = make_member("management")
    for index in range(6):
        target = make_machine(f"T{index}")
        make_work_order(
            target,
            downtime=(now - timedelta(days=10 + index), now - timedelta(days=10 + index, hours=-1)),
        )
    assert len(widget(api_client, user, "top_machines")["items"]) == 5


def test_items_are_limited_to_ten(api_client, manager, machine, make_work_order, now):
    for _index in range(12):
        set_fields(make_work_order(machine, state="APPROVED"), due_date=now - timedelta(days=1))
    body = widget(api_client, manager, "overdue_work_orders")
    assert body["total"] == 12
    assert len(body["items"]) == 10


def test_unknown_widget_is_not_found(api_client, manager):
    api_client.force_authenticate(manager)
    assert api_client.get(f"{URL}nope/").status_code == 404


def test_inaccessible_widget_is_forbidden(api_client, make_member, site):
    api_client.force_authenticate(make_member("requester", site))
    assert api_client.get(f"{URL}site_kpis/").status_code == 403
