from datetime import date
from decimal import Decimal

import pytest

from apps.core.seed import seed_core
from apps.people.models import (
    ContractType,
    EmergencyContact,
    Employee,
    EmployeeCategory,
    EmployeeRate,
    LaborRate,
    PersonalDataAccessLog,
    RateSource,
    Trade,
)
from apps.people.seed import seed_people, seed_rates
from apps.people.services.rates import rate_on, standard_cost

pytestmark = pytest.mark.django_db


@pytest.fixture
def org():
    org = seed_core("Demo-2026!")  # organisation, sites, comptes et tiers de démonstration
    seed_people(org)
    return org


def test_the_rates_seed_runs_once(org):
    seed_rates(org)
    summary = seed_rates(org)
    assert summary == "40 coûts standard, 20 taux individuels, 11 contacts d'urgence"
    assert LaborRate.objects.filter(organisation=org).count() == 40
    rated = EmployeeRate.objects.filter(employee__organisation=org).values("employee").distinct()
    assert rated.count() == 20  # les 20 internes de la maintenance (pas les opérateurs)
    assert EmergencyContact.objects.filter(employee__organisation=org).count() == 11


def test_each_trade_and_category_has_a_closed_2025_period_and_an_open_2026_one(org):
    seed_rates(org)
    rates = LaborRate.objects.filter(organisation=org)
    assert {rate.source for rate in rates} == {RateSource.CONTRACT}
    closed = rates.filter(valid_from=date(2025, 1, 1))
    assert closed.count() == 20
    assert set(closed.values_list("valid_to", flat=True)) == {date(2025, 12, 31)}
    open_rates = rates.filter(valid_from=date(2026, 1, 1))
    assert open_rates.count() == 20
    assert set(open_rates.values_list("valid_to", flat=True)) == {None}


def test_the_2026_base_by_category_with_the_automation_and_electrical_premium(org):
    seed_rates(org)
    on_2026, on_2025 = date(2026, 6, 15), date(2025, 6, 15)

    def cost(code, category, on):
        return rate_on(Trade.objects.get(organisation=org, code=code), category, on).hourly_cost

    assert cost("MEC", EmployeeCategory.OPERATOR, on_2026) == Decimal("12.500")
    assert cost("MEC", EmployeeCategory.TECHNICIAN, on_2026) == Decimal("18.500")
    assert cost("HYD", EmployeeCategory.SUPERVISOR, on_2026) == Decimal("24.000")
    assert cost("UTI", EmployeeCategory.EXECUTIVE, on_2026) == Decimal("38.000")
    assert cost("AUT", EmployeeCategory.TECHNICIAN, on_2026) == Decimal("19.500")
    assert cost("ELE", EmployeeCategory.EXECUTIVE, on_2026) == Decimal("39.000")
    # 2025 = 2026 × 0,93, arrondi au millième.
    assert cost("MEC", EmployeeCategory.TECHNICIAN, on_2025) == Decimal("17.205")
    assert cost("AUT", EmployeeCategory.SUPERVISOR, on_2025) == Decimal("23.250")
    assert cost("ELE", EmployeeCategory.OPERATOR, on_2025) == Decimal("12.555")


def test_the_demo_technician_standard_cost_follows_the_date(org):
    seed_rates(org)
    technician = Employee.objects.get(organisation=org, user__email="technicien@demo.gmao")
    assert standard_cost(technician, date(2026, 6, 1)) == Decimal("18.500")
    assert standard_cost(technician, date(2025, 6, 1)) == Decimal("17.205")


def test_individual_rates_come_from_the_erp_or_the_contract(org):
    seed_rates(org)
    rates = EmployeeRate.objects.filter(employee__organisation=org)
    assert {rate.source for rate in rates} == {RateSource.ERP, RateSource.CONTRACT}
    assert all(rate.external_ref for rate in rates.filter(source=RateSource.ERP))
    assert rates.filter(employee__user__email="technicien@demo.gmao").exists()
    assert not rates.filter(employee__contract_type=ContractType.SUBCONTRACTOR).exists()


def test_contract_rates_stay_within_92_to_112_percent_of_the_standard(org):
    seed_rates(org)
    rates = EmployeeRate.objects.filter(employee__organisation=org, source=RateSource.CONTRACT)
    assert rates.filter(valid_from=date(2025, 1, 1)).exists()
    for rate in rates.select_related("employee"):
        standard = standard_cost(rate.employee, rate.valid_from)
        assert Decimal("0.92") <= round(rate.hourly_cost / standard, 2) <= Decimal("1.12")


def test_emergency_contacts_belong_to_internal_staff_only(org):
    seed_rates(org)
    contacts = EmergencyContact.objects.filter(employee__organisation=org)
    assert not contacts.filter(employee__contract_type=ContractType.SUBCONTRACTOR).exists()
    assert contacts.filter(employee__user__email="technicien@demo.gmao").exists()
    assert all(contact.full_name and contact.phone for contact in contacts)


def test_the_seed_writes_no_access_log_line(org):
    seed_rates(org)
    seed_rates(org)
    assert not PersonalDataAccessLog.objects.filter(organisation=org).exists()
