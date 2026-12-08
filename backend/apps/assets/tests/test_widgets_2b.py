"""Widgets d'accueil de la phase 2B (lot 19.2, E73)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.analytics.services.dashboard import default_codes
from apps.analytics.widgets import REGISTRY, ROLE_DEFAULTS
from apps.assets.models import MachineParameter
from apps.assets.services import parameters, readings

pytestmark = pytest.mark.django_db
D = Decimal


def render(code, user):
    return REGISTRY[code].render(user)


def parameter(machine, code="TEMP", *, critical=False):
    return MachineParameter.objects.create(
        asset=machine,
        code=code,
        name=f"Paramètre {code}",
        category="PROCESS",
        nominal_value=D(140),
        min_value=D(135),
        max_value=D(145),
        is_critical=critical,
        deviation_action="ALERT",
    )


def test_pending_critical_changes_reach_the_approvers(machine, make_member, site):
    technician = make_member("technician", site)
    manager = make_member("maintenance_manager", site)
    parameters.request_change(
        parameter(machine, critical=True),
        field="MAX",
        new_value=D(147),
        reason="Essai matière",
        user=technician,
    )
    parameters.request_change(
        parameter(machine, "PRESS"), field="NOMINAL", new_value=D(141), reason="x", user=technician
    )  # non critique : appliquée, pas en attente
    data = render("parameter_approvals", manager)
    assert data["total"] == 1
    item = data["items"][0]
    assert (item["kind"], item["id"], item["code"]) == ("asset", machine.pk, "PR-400")
    assert item["title"] == "Paramètre TEMP" and "145 → 147" in item["detail"]
    assert not REGISTRY["parameter_approvals"].available(technician)


def test_only_the_latest_out_of_tolerance_reading_is_an_alert(machine, make_member, site):
    technician = make_member("technician", site)
    manager = make_member("maintenance_manager", site)
    temperature, pressure = parameter(machine), parameter(machine, "PRESS")
    now = timezone.now()
    readings.record_reading(temperature, "150", user=technician, read_at=now - timedelta(hours=3))
    readings.record_reading(temperature, "141", user=technician, read_at=now - timedelta(hours=1))
    readings.record_reading(pressure, "130", user=technician, read_at=now - timedelta(hours=2))
    readings.record_reading(pressure, "160", user=technician, read_at=now - timedelta(days=9))
    data = render("parameter_alerts", manager)
    assert data["total"] == 1  # température revenue dans la tolérance, pression hors tolérance
    assert data["items"][0]["title"] == "Paramètre PRESS"
    assert "130" in data["items"][0]["detail"]


def test_week_load_and_reassign_render_for_a_planner(make_member, site):
    planner = make_member("planner", site)
    load = render("week_load", planner)
    assert [row["key"] for row in load["values"]] == ["load", "capacity", "rate"]
    assert render("assignments_to_reassign", planner)["total"] == 0


def test_training_needs_list_people_below_their_target(make_member, site, org):
    from apps.people.models import Employee, EmployeeSkill, JobTitle, Skill, TargetSkillLevel

    hr = make_member("hr", site)
    title = JobTitle.objects.create(organisation=org, code="TEC", name="Technicien")
    welding = Skill.objects.create(organisation=org, code="SOU", name="Soudage")
    hydraulics = Skill.objects.create(organisation=org, code="HYD", name="Hydraulique")
    TargetSkillLevel.objects.create(job_title=title, skill=welding, target_level=3)
    TargetSkillLevel.objects.create(job_title=title, skill=hydraulics, target_level=2)
    late = Employee.objects.create(
        organisation=org,
        site=site,
        employee_number="M1",
        first_name="Ali",
        last_name="Ben",
        job_title=title,
    )
    ready = Employee.objects.create(
        organisation=org,
        site=site,
        employee_number="M2",
        first_name="Sami",
        last_name="Zid",
        job_title=title,
    )
    for person, levels in ((late, (2, 2)), (ready, (3, 2))):
        for skill, level in zip((welding, hydraulics), levels, strict=True):
            EmployeeSkill.objects.create(
                employee=person, skill=skill, level=level, assessed_on=date(2026, 1, 1)
            )
    data = render("training_needs", hr)
    assert data["total"] == 1
    assert (data["items"][0]["code"], data["items"][0]["detail"]) == ("M1", "Soudage 2/3")
    assert data["values"][1]["value"] == 1


def test_role_defaults_include_the_2b_widgets(make_member, site):
    assert {"parameter_approvals", "parameter_alerts"} <= set(ROLE_DEFAULTS["maintenance_manager"])
    assert {"week_load", "assignments_to_reassign"} <= set(ROLE_DEFAULTS["planner"])
    hr = make_member("hr", site)
    available = {code for code, widget in REGISTRY.items() if widget.available(hr)}
    assert default_codes(hr, available) == [
        "expiring_certifications",
        "ppe_renewals",  # lot 23.1
        "training_needs",
        "upcoming_trainings",  # lot 24.1
    ]


def test_the_2b_seed_opens_one_parameter_alert():
    from apps.analytics.seed_2b import seed_phase2b
    from apps.assets.seed import seed_assets
    from apps.assets.seed_parameters import seed_parameters
    from apps.core.models import User
    from apps.core.seed import seed_core
    from apps.locations.seed import seed_locations

    org = seed_core("Demo-2026!")
    seed_locations(org)
    seed_assets(org)
    seed_parameters(org)
    summary = seed_phase2b(org)
    assert seed_phase2b(org) == summary == "phase 2B : 1 paramètre hors tolérance"
    oil = MachineParameter.objects.get(asset__code="PR-250", code="T-HUILE")
    assert oil.readings.filter(status="OUT_OF_TOLERANCE").count() == 1
    manager = User.objects.get(email="responsable@demo.gmao")
    assert render("parameter_alerts", manager)["items"][0]["code"] == "PR-250"
