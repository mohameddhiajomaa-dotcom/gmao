"""Compétences, niveaux, cibles et formation machine (lot 14.1)."""

from datetime import date, timedelta

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from apps.core.rbac import has_perm_somewhere
from apps.people.models import JobTitle, MachineQualification, Skill, TargetSkillLevel
from apps.people.services import skills

pytestmark = pytest.mark.django_db


@pytest.fixture
def hydraulics(org, trades):
    return skills.save_skill(
        Skill(
            organisation=org,
            trade=trades["MEC"],
            code="HYD-PROP",
            name="Hydraulique proportionnelle",
        )
    )


def test_skill_code_unique_in_organisation(org, hydraulics):
    with pytest.raises(ValidationError) as error:
        skills.save_skill(Skill(organisation=org, code="hyd-prop", name="Doublon"))
    assert "code" in error.value.message_dict


def test_set_level_creates_updates_and_clears(technician, hydraulics, manager_user):
    row = skills.set_level(technician, hydraulics, 2, actor=manager_user)
    assert (row.level, row.assessed_by, row.assessed_on) == (2, manager_user, timezone.localdate())
    row = skills.set_level(
        technician, hydraulics, 4, actor=manager_user, assessed_on=date(2026, 1, 5)
    )
    assert (row.level, row.assessed_on) == (4, date(2026, 1, 5))
    assert technician.skills.count() == 1
    assert skills.set_level(technician, hydraulics, None, actor=manager_user) is None
    assert technician.skills.count() == 0


def test_level_range(technician, hydraulics, manager_user):
    for level in (0, 5):
        with pytest.raises(ValidationError) as error:
            skills.set_level(technician, hydraulics, level, actor=manager_user)
        assert "level" in error.value.message_dict


def test_team_leader_rates_only_his_team(
    technician, other_technician, hydraulics, team_leader_user
):
    assert skills.set_level(technician, hydraulics, 3, actor=team_leader_user).level == 3
    with pytest.raises(PermissionDenied):
        skills.set_level(other_technician, hydraulics, 3, actor=team_leader_user)


def test_technician_cannot_rate(technician, hydraulics, technician_user):
    with pytest.raises(PermissionDenied):
        skills.set_level(technician, hydraulics, 3, actor=technician_user)


def test_target_per_job_title(tech_title, hydraulics, manager_user):
    target = skills.save_target(tech_title, hydraulics, 3, actor=manager_user)
    assert TargetSkillLevel.objects.get(job_title=tech_title, skill=hydraulics).target_level == 3
    skills.save_target(tech_title, hydraulics, 2, actor=manager_user)
    assert TargetSkillLevel.objects.filter(job_title=tech_title).count() == 1
    assert skills.save_target(tech_title, hydraulics, None, actor=manager_user) is None
    assert not TargetSkillLevel.objects.filter(pk=target.pk).exists()
    assert JobTitle.objects.filter(pk=tech_title.pk).exists()


def test_qualification_requires_a_machine_of_the_site(
    technician, machine, component, other_machine, manager_user
):
    for asset in (component, other_machine):
        with pytest.raises(ValidationError) as error:
            skills.save_qualification(
                MachineQualification(
                    employee=technician, asset=asset, level="TRAINED", trained_on=date(2026, 3, 2)
                ),
                actor=manager_user,
            )
        assert "asset" in error.value.message_dict


def test_qualified_on_respects_level_and_validity(technician, machine, manager_user):
    today = timezone.localdate()
    qualification = skills.save_qualification(
        MachineQualification(
            employee=technician, asset=machine, level="TRAINED", trained_on=date(2026, 3, 2)
        ),
        actor=manager_user,
    )
    assert not skills.qualified_on(technician, machine, today)
    assert skills.qualified_on(technician, machine, today, allow_trained=True)
    qualification.level = "AUTHORIZED"
    qualification.valid_until = today + timedelta(days=10)
    skills.save_qualification(qualification, actor=manager_user)
    assert skills.qualified_on(technician, machine, today)
    assert not skills.qualified_on(technician, machine, today + timedelta(days=11))


def test_roles_hold_the_skill_permissions(make_member, site):
    assert has_perm_somewhere(
        make_member("maintenance_manager", site), "people.change_employeeskill"
    )
    assert has_perm_somewhere(make_member("team_leader", site), "people.manage_team_skill")
    assert has_perm_somewhere(make_member("technician", site), "people.view_employeeskill")
    assert not has_perm_somewhere(make_member("technician", site), "people.change_employeeskill")
    assert has_perm_somewhere(make_member("hr", site), "people.change_targetskilllevel")
