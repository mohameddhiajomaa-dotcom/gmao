from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.core.models import AuditLogEntry
from apps.people.models import LaborRate
from apps.people.services import rates

pytestmark = pytest.mark.django_db

PERIOD_TAKEN = {"valid_from": ["Une période existe déjà à cette date."]}


@pytest.fixture
def add(org, trades):
    def make(cost, day, trade="MEC", category="TECHNICIAN"):
        return rates.add_labor_rate(
            organisation=org,
            trade=trades[trade],
            category=category,
            hourly_cost=Decimal(cost),
            valid_from=day,
        )

    return make


def test_a_new_rate_closes_the_open_one_the_day_before(add, trades):
    first = add("17.205", date(2025, 1, 1))
    second = add("18.500", date(2026, 1, 1))
    first.refresh_from_db()
    assert (first.valid_to, second.valid_to) == (date(2025, 12, 31), None)
    mechanic = trades["MEC"]
    assert rates.rate_on(mechanic, "TECHNICIAN", date(2025, 6, 15)) == first
    assert rates.rate_on(mechanic, "TECHNICIAN", date(2026, 6, 15)) == second
    assert rates.rate_on(mechanic, "TECHNICIAN", date(2024, 6, 15)) is None
    assert rates.rate_on(mechanic, "SUPERVISOR", date(2026, 6, 15)) is None


def test_a_rate_inside_a_closed_period_is_refused(add):
    add("17.205", date(2025, 1, 1))
    add("18.500", date(2026, 1, 1))
    with pytest.raises(ValidationError) as error:
        add("17.900", date(2025, 7, 1))
    assert error.value.message_dict == PERIOD_TAKEN


def test_two_rates_on_the_same_day_or_before_a_later_one_are_refused(add):
    add("18.500", date(2026, 1, 1))
    for day in (date(2026, 1, 1), date(2025, 6, 1)):
        with pytest.raises(ValidationError) as error:
            add("19.000", day)
        assert error.value.message_dict == PERIOD_TAKEN
    assert LaborRate.objects.count() == 1


def test_other_trades_and_categories_have_their_own_periods(add):
    add("18.500", date(2026, 1, 1))
    other = add("19.500", date(2026, 1, 1), trade="ELE")
    supervisor = add("24.000", date(2026, 1, 1), category="SUPERVISOR")
    assert (other.valid_to, supervisor.valid_to) == (None, None)


def test_deleting_the_last_rate_reopens_the_previous_one(add):
    first = add("17.205", date(2025, 1, 1))
    second = add("18.500", date(2026, 1, 1))
    rates.delete_labor_rate(second)
    first.refresh_from_db()
    assert first.valid_to is None
    assert LaborRate.objects.count() == 1


def test_updating_changes_the_cost_and_source_not_the_dates(add):
    rate = add("18.500", date(2026, 1, 1))
    rates.update_labor_rate(rate, hourly_cost=Decimal("18.750"), source="ERP", external_ref="P-1")
    rate.refresh_from_db()
    assert (rate.hourly_cost, rate.source, rate.external_ref) == (Decimal("18.750"), "ERP", "P-1")
    with pytest.raises(ValueError):
        rates.update_labor_rate(rate, valid_from=date(2026, 2, 1))


def test_a_cost_must_be_positive(add):
    for cost in ("0", "-1"):
        with pytest.raises(ValidationError) as error:
            add(cost, date(2026, 1, 1))
        assert "hourly_cost" in error.value.message_dict


def test_standard_cost_uses_the_primary_trade_and_the_category(add, trades, make_employee):
    add("18.500", date(2026, 1, 1))
    add("19.500", date(2026, 1, 1), trade="ELE")
    technician = make_employee(
        "M0001", trades=[trades["ELE"], trades["MEC"]], primary_trade=trades["MEC"]
    )
    assert rates.standard_cost(technician, date(2026, 6, 1)) == Decimal("18.500")
    assert rates.standard_cost(technician, date(2025, 6, 1)) is None


def test_standard_cost_is_none_without_trade_or_rate(add, trades, make_employee):
    add("18.500", date(2026, 1, 1))
    assert rates.standard_cost(make_employee("M0001"), date(2026, 6, 1)) is None
    supervisor = make_employee("M0002", trades=[trades["MEC"]], category="SUPERVISOR")
    assert rates.standard_cost(supervisor, date(2026, 6, 1)) is None


def test_labor_rates_are_audited(add):
    rate = add("18.500", date(2026, 1, 1))
    assert AuditLogEntry.objects.filter(object_pk=str(rate.pk), action="CREATE").exists()


def test_individual_rates_follow_the_same_periods(make_employee):
    technician = make_employee("M0001")
    first = rates.add_employee_rate(
        technician, hourly_cost=Decimal("21.000"), valid_from=date(2025, 1, 1), source="ERP"
    )
    second = rates.add_employee_rate(
        technician, hourly_cost=Decimal("22.000"), valid_from=date(2026, 1, 1)
    )
    first.refresh_from_db()
    assert (first.valid_to, second.valid_to, first.source) == (date(2025, 12, 31), None, "ERP")
    with pytest.raises(ValidationError) as error:
        rates.add_employee_rate(technician, hourly_cost=Decimal("1"), valid_from=date(2025, 6, 1))
    assert error.value.message_dict == PERIOD_TAKEN
    other = make_employee("M0002")  # chaque personne a ses périodes
    assert (
        rates.add_employee_rate(
            other, hourly_cost=Decimal("20"), valid_from=date(2025, 6, 1)
        ).valid_to
        is None
    )
    rates.delete_employee_rate(second)
    first.refresh_from_db()
    assert first.valid_to is None


def test_the_standard_cost_ignores_individual_rates(add, trades, make_employee):
    add("18.500", date(2026, 1, 1))
    technician = make_employee("M0001", trades=[trades["MEC"]])
    rates.add_employee_rate(technician, hourly_cost=Decimal("30.000"), valid_from=date(2026, 1, 1))
    assert rates.standard_cost(technician, date(2026, 6, 1)) == Decimal("18.500")


def test_individual_rates_stay_out_of_the_audit_log(make_employee):
    from django.contrib.contenttypes.models import ContentType

    from apps.people.models import EmployeeRate

    technician = make_employee("M0001")
    rate = rates.add_employee_rate(
        technician, hourly_cost=Decimal("21.000"), valid_from=date(2026, 1, 1)
    )
    rates.update_employee_rate(rate, hourly_cost=Decimal("21.500"))
    rates.delete_employee_rate(rate)
    kind = ContentType.objects.get_for_model(EmployeeRate)
    assert not AuditLogEntry.objects.filter(content_type=kind).exists()
