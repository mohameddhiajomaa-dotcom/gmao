"""Astreintes : planning tournant et personne d'astreinte en cours (lot 13.2)."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError

from apps.core.rbac import has_perm_somewhere
from apps.people.models import OnCallShift
from apps.people.services import oncall

pytestmark = pytest.mark.django_db

TUNIS = ZoneInfo("Africa/Tunis")
MONDAY = date(2026, 11, 2)


def at(day: date, hour: int) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=TUNIS)


@pytest.fixture
def people(make_employee):
    return [
        make_employee("T0001", "Amine", "Mansour", work_phone="+216 74 401 107"),
        make_employee("T0002", "Bilel", "Haddad", work_phone="+216 74 402 114"),
        make_employee("T0003", "Fares", "Zouari", work_phone="+216 74 403 121"),
    ]


def test_generate_rotates_people_weekly(site, people):
    shifts = oncall.generate(site, employees=people, start=MONDAY, days=7, turns=4)
    assert [shift.employee for shift in shifts] == [people[0], people[1], people[2], people[0]]
    assert shifts[0].starts_at == at(MONDAY, 8)
    assert shifts[0].ends_at == at(MONDAY + timedelta(days=7), 8)
    assert shifts[3].ends_at == at(MONDAY + timedelta(days=28), 8)


def test_generate_refuses_overlap_and_writes_nothing(site, people):
    oncall.generate(site, employees=people[:1], start=MONDAY + timedelta(days=14), turns=1)
    with pytest.raises(ValidationError) as error:
        oncall.generate(site, employees=people, start=MONDAY, turns=3)
    assert "starts_at" in error.value.message_dict
    assert OnCallShift.objects.count() == 1


def test_current_finds_the_running_shift(site, other_site, people):
    oncall.generate(site, employees=people, start=MONDAY, turns=2)
    assert oncall.current(site, at(date(2026, 11, 10), 3)).employee == people[1]
    assert oncall.current(site, at(MONDAY, 7)) is None
    assert oncall.current(other_site, at(date(2026, 11, 10), 3)) is None


def test_phone_defaults_to_work_phone(site, people):
    shift = oncall.save_on_call(
        OnCallShift(site=site, employee=people[0], starts_at=at(MONDAY, 8), ends_at=at(MONDAY, 20))
    )
    assert shift.phone == "+216 74 401 107"
    shift.contact_phone = "98 123 456"
    assert shift.phone == "98 123 456"


def test_employee_must_be_active_on_site(site, other_site, make_employee):
    elsewhere = make_employee("T0009", "Imen", "Saidi", site=other_site)
    with pytest.raises(ValidationError) as error:
        oncall.save_on_call(
            OnCallShift(
                site=site, employee=elsewhere, starts_at=at(MONDAY, 8), ends_at=at(MONDAY, 20)
            )
        )
    assert "employee" in error.value.message_dict


def test_roles_hold_the_on_call_permissions(make_member, site):
    assert has_perm_somewhere(make_member("technician", site), "people.view_oncallshift")
    assert has_perm_somewhere(make_member("requester", site), "people.view_oncallshift")
    assert not has_perm_somewhere(make_member("technician", site), "people.add_oncallshift")
    assert has_perm_somewhere(make_member("maintenance_manager", site), "people.add_oncallshift")
