"""Planning : candidats (affectation intelligente) et charge / capacité (lot 17.1)."""

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from apps.people.models import Absence, CertificationType
from apps.people.services import certifications
from apps.work.models import BaseState as S
from apps.work.services import planning, requirements

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")
MONDAY = date(2026, 11, 23)


def at(hour, day=MONDAY):
    return datetime(day.year, day.month, day.day, hour, tzinfo=TUNIS)


@pytest.fixture
def approved(make_wo, manager_user, move):
    def make(**fields):
        fields.setdefault("estimated_hours", Decimal(2))
        return move(make_wo(**fields), manager_user, S.APPROVED)

    return make


def by_name(rows):
    return {row["name"]: row for row in rows}


def kinds(row):
    return {issue["kind"] for issue in row["issues"]}


def test_candidates_are_sorted_by_conditions_then_load(
    approved, planner_user, technician, leader, other_technician, day_shifts
):
    busy_order = approved(title="Autre travail")
    planning.schedule(busy_order, user=planner_user, employee=leader, start=at(13), end=at(15))
    order = approved(title="Graissage")
    rows = planning.candidates(order, user=planner_user, start=at(8), end=at(10))
    assert [row["name"] for row in rows][:2] == ["Amine Mansour", "Hichem Jlassi"]
    named = by_name(rows)
    assert named["Amine Mansour"]["ok"] and named["Hichem Jlassi"]["ok"]
    assert named["Hichem Jlassi"]["load_hours"] == Decimal("2.00")
    assert named["Amine Mansour"]["capacity_hours"] == Decimal("40.00")
    assert kinds(named["Bilel Haddad"]) == {"AVAILABILITY"}  # sans calendrier : hors poste


def test_absent_or_already_booked_is_unavailable(
    approved, planner_user, technician, leader, day_shifts
):
    Absence.objects.create(
        employee=technician, starts_at=at(0), ends_at=at(23), absence_type="LEAVE"
    )
    other = approved(title="Déjà pris")
    planning.schedule(other, user=planner_user, employee=leader, start=at(9), end=at(11))
    order = approved(title="Graissage")
    named = by_name(planning.candidates(order, user=planner_user, start=at(8), end=at(10)))
    assert kinds(named["Amine Mansour"]) == {"AVAILABILITY"}
    assert kinds(named["Hichem Jlassi"]) == {"AVAILABILITY"}
    assert other.code in named["Hichem Jlassi"]["issues"][0]["message"]


def test_missing_certification(approved, org, planner_user, technician, day_shifts):
    certifications.default_types(org)
    b2v = CertificationType.objects.get(organisation=org, code="B2V")
    order = approved(title="Armoire")
    requirements.set_requirements(
        order, user=planner_user, certification_types=[b2v], skills=[], machine_qualification=False
    )
    named = by_name(planning.candidates(order, user=planner_user, start=at(8), end=at(10)))
    assert kinds(named["Amine Mansour"]) == {"CERTIFICATION"}
    assert not named["Amine Mansour"]["ok"]


def test_load_and_capacity_by_week_and_trade(
    approved, planner_user, technician, leader, day_shifts, trades, site
):
    order = approved(title="Graissage")
    planning.schedule(order, user=planner_user, employee=technician, start=at(8), end=at(11))
    approved(title="À planifier", estimated_hours=Decimal(5))
    result = planning.load_capacity(planner_user, site_id=site.pk, start=MONDAY, weeks=2)
    assert result["weeks"] == [MONDAY, date(2026, 11, 30)]
    first = next(row for row in result["rows"] if row["week"] == MONDAY and row["code"] == "MEC")
    assert (first["load"], first["capacity"]) == (Decimal("3.00"), Decimal("80.00"))
    assert sum(row["hours"] for row in result["backlog"]) == Decimal("5.00")


def test_api(api_client, approved, planner_user, technician, day_shifts, site):
    order = approved(title="Graissage")
    api_client.force_authenticate(planner_user)
    response = api_client.get(
        "/api/v1/planning/candidates/",
        {"work_order": str(order.pk), "start": at(8).isoformat(), "end": at(10).isoformat()},
    )
    assert response.status_code == 200, response.json()
    assert response.json()[0]["name"] == "Amine Mansour"
    load = api_client.get(
        "/api/v1/planning/load-capacity/",
        {"site": str(site.pk), "from": "2026-11-23", "weeks": 9},
    )
    assert load.status_code == 400


def test_api_flags_external_without_induction(
    api_client, approved, planner_user, make_employee, day_shifts, site, org
):
    """Lot 23.1 : le panneau des candidats reçoit le manque `INDUCTION` (règle 14)."""
    from apps.core.models import Company

    company = Company.objects.create(organisation=org, code="TI-09", name="Hydro SA", types=[])
    make_employee(
        "X0001",
        "Tarek",
        "Jaziri",
        contract_type="SUBCONTRACTOR",
        employer_company=company,
        team=day_shifts.team if hasattr(day_shifts, "team") else None,
    )
    order = approved(title="Graissage")
    api_client.force_authenticate(planner_user)
    response = api_client.get(
        "/api/v1/planning/candidates/",
        {"work_order": str(order.pk), "start": at(8).isoformat(), "end": at(10).isoformat()},
    )
    assert response.status_code == 200, response.json()
    tarek = next(row for row in response.json() if row["name"] == "Tarek Jaziri")
    assert "INDUCTION" in [issue["kind"] for issue in tarek["issues"]]
    assert tarek["ok"] is False
