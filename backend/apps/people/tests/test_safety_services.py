"""Lot 23.1 (E78) : dotations EPI, renouvellement, accueils sécurité, profils externes, alertes."""

from datetime import date

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.core.models import LookupValue, Notification
from apps.people.models import SafetyInduction
from apps.people.services import safety

pytestmark = pytest.mark.django_db


@pytest.fixture
def gloves(org):
    return LookupValue.objects.get(organisation=org, domain="ppe", code="GANTS")


@pytest.fixture
def person(make_employee):
    return make_employee("M0010")


@pytest.fixture
def manager_with_user(make_employee, org):
    from apps.core.tests.factories import UserFactory
    from apps.people.models import Employee

    boss = make_employee("M0099", "Karim", "Trabelsi")
    Employee.objects.filter(pk=boss.pk).update(user=UserFactory(organisation=org))
    boss.refresh_from_db()
    return boss


def test_issue_defaults_renewal_to_twelve_months(person, gloves, admin):
    issue = safety.issue_ppe(
        person, ppe_type=gloves, size="9", issued_on=date(2026, 3, 15), actor=admin
    )
    assert issue.renewal_due_on == date(2027, 3, 15)
    assert issue.quantity == 1 and issue.returned_on is None
    with pytest.raises(ValidationError):
        safety.issue_ppe(
            person,
            ppe_type=gloves,
            issued_on=date(2026, 3, 15),
            renewal_due_on=date(2026, 1, 1),
            actor=admin,
        )


def test_renew_closes_previous_and_refuses_twice(person, gloves, admin):
    first = safety.issue_ppe(
        person, ppe_type=gloves, size="9", issued_on=date(2025, 3, 1), actor=admin
    )
    second = safety.renew_ppe(first, issued_on=date(2026, 3, 1), actor=admin)
    first.refresh_from_db()
    assert first.returned_on == date(2026, 3, 1) and first.replaced_by == second
    assert (second.ppe_type, second.size, second.renewal_due_on) == (gloves, "9", date(2027, 3, 1))
    with pytest.raises(BusinessRuleError):
        safety.renew_ppe(first, actor=admin)


def test_induction_valid_on_its_site_and_dates(person, site, other_site, admin):
    induction = safety.save_induction(
        SafetyInduction(employee=person, site=site, completed_on=date(2026, 1, 10)), actor=admin
    )
    assert induction.valid_until == date(2027, 1, 10)
    assert safety.induction_valid(person, site.pk, date(2026, 6, 1))
    assert safety.induction_valid(person, site.pk, date(2027, 1, 10))
    assert not safety.induction_valid(person, site.pk, date(2027, 1, 11))
    assert not safety.induction_valid(person, site.pk, date(2026, 1, 9))
    assert not safety.induction_valid(person, other_site.pk, date(2026, 6, 1))
    with pytest.raises(ValidationError):
        safety.save_induction(
            SafetyInduction(
                employee=person,
                site=site,
                completed_on=date(2026, 1, 10),
                valid_until=date(2025, 1, 1),
            ),
            actor=admin,
        )


def test_external_profile_only_for_subcontractors(make_employee, contractor, person, admin):
    with pytest.raises(ValidationError):
        safety.save_external_profile(person, actor=admin, access_badge="B-12")
    external = make_employee("X0001", contract_type="SUBCONTRACTOR", employer_company=contractor)
    profile = safety.save_external_profile(
        external,
        actor=admin,
        prevention_plan_ref="PP-2026-014",
        prevention_plan_valid_until=date(2026, 12, 31),
        intervention_start=date(2026, 9, 1),
        intervention_end=date(2026, 12, 31),
        access_badge="B-12",
    )
    assert profile.employee == external and profile.access_badge == "B-12"
    with pytest.raises(ValidationError):
        safety.save_external_profile(
            external,
            actor=admin,
            intervention_start=date(2026, 9, 1),
            intervention_end=date(2026, 8, 1),
        )


def test_alerts_sent_once_per_threshold(make_employee, site, gloves, admin, manager_with_user):
    person = make_employee("M0011", manager=manager_with_user)
    safety.issue_ppe(
        person,
        ppe_type=gloves,
        issued_on=date(2025, 12, 20),
        renewal_due_on=date(2026, 12, 20),
        actor=admin,
    )
    safety.save_induction(
        SafetyInduction(
            employee=person,
            site=site,
            completed_on=date(2025, 12, 24),
            valid_until=date(2026, 12, 24),
        ),
        actor=admin,
    )
    assert safety.send_alerts(date(2026, 11, 1)) == 0
    assert safety.send_alerts(date(2026, 11, 25)) == 2
    assert safety.send_alerts(date(2026, 11, 26)) == 0
    assert safety.send_alerts(date(2026, 12, 20)) == 1
    assert Notification.objects.filter(recipient=manager_with_user.user).count() == 3
