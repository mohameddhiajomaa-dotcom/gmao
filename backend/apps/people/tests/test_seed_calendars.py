"""Jeu de démonstration des calendriers, absences et heures supplémentaires (lot 13.1)."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core import mail
from django.utils import timezone

from apps.assets.seed import seed_assets, seed_bom
from apps.core.models import Site
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.models import (
    Employee,
    EmployeeCategory,
    EmployeeStatus,
    Holiday,
    OnCallShift,
    Overtime,
)
from apps.people.seed import seed_people, seed_rates
from apps.people.seed_calendars import seed_calendars
from apps.people.services import availability, oncall
from apps.work.models import WorkOrderAssignment
from apps.work.seed import seed_work

pytestmark = pytest.mark.django_db


def next_monday(after: date) -> date:
    day = after + timedelta(days=1)
    while day.weekday() != 0:
        day += timedelta(days=1)
    return day


def test_the_calendars_seed(django_capture_on_commit_callbacks):
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_work(org)
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        summary = seed_calendars(org)
    with django_capture_on_commit_callbacks(execute=True):
        assert seed_calendars(org) == summary
    assert summary.startswith("calendriers : ")

    today = timezone.localdate()
    technicians = Employee.objects.filter(
        organisation=org, status=EmployeeStatus.ACTIVE, category=EmployeeCategory.TECHNICIAN
    )
    for person in technicians:
        assert availability.calendar_of(person, today) is not None, person.employee_number

    sfx = Site.objects.get(organisation=org, code="SFX")
    monday = next_monday(today)
    while Holiday.objects.filter(organisation=org, day=monday).exists():
        monday = next_monday(monday)
    six = datetime.combine(monday, time(6), tzinfo=ZoneInfo("Africa/Tunis"))
    assert availability.on_shift(sfx, six)

    assert Holiday.objects.filter(organisation=org, day__year=today.year).count() >= 8
    assert WorkOrderAssignment.objects.filter(
        work_order__organisation=org, to_reassign=True
    ).exists()
    assert Overtime.objects.filter(employee__organisation=org, status="APPROVED").count() == 4
    assert Overtime.objects.filter(employee__organisation=org, status="PENDING").count() == 2
    for code in ("SFX", "SOU"):
        site = Site.objects.get(organisation=org, code=code)
        assert oncall.current(site) is not None, code
    assert OnCallShift.objects.filter(
        site__organisation=org, starts_at__gt=timezone.now() + timedelta(days=60)
    ).exists()
    assert mail.outbox == []
