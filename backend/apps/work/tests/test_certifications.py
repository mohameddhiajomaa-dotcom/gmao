"""Habilitations et aptitude médicale (lot 14.2, SPEC 9.5)."""

from datetime import date

import pytest
from django.core.exceptions import PermissionDenied

from apps.core.rbac import has_perm_somewhere
from apps.people.models import AccessAction, Certification, CertificationType, PersonalDataAccessLog
from apps.people.services import certifications

pytestmark = pytest.mark.django_db


@pytest.fixture
def b2v(org):
    certifications.default_types(org)
    return CertificationType.objects.get(organisation=org, code="B2V")


def test_default_types_are_idempotent(org):
    first = certifications.default_types(org)
    certifications.default_types(org)
    assert CertificationType.objects.filter(organisation=org).count() == len(first) >= 10
    assert set(CertificationType.objects.get(organisation=org, code="BR").alert_days) == {60, 30}


def test_expiry_defaults_from_validity(b2v, technician, manager_user):
    row = certifications.save_certification(
        Certification(employee=technician, certification_type=b2v, obtained_on=date(2025, 3, 10)),
        actor=manager_user,
    )
    assert row.expires_on == date(2028, 3, 10)  # 36 mois


def test_valid_on_dates(b2v, technician, manager_user):
    certifications.save_certification(
        Certification(
            employee=technician,
            certification_type=b2v,
            obtained_on=date(2025, 1, 1),
            expires_on=date(2026, 12, 1),
        ),
        actor=manager_user,
    )
    assert certifications.valid_on(technician, b2v, date(2026, 11, 30))
    assert not certifications.valid_on(technician, b2v, date(2026, 12, 2))
    assert not certifications.valid_on(technician, b2v, date(2024, 12, 31))


def test_alerts_reset_when_expiry_changes(b2v, technician, manager_user):
    row = certifications.save_certification(
        Certification(
            employee=technician,
            certification_type=b2v,
            obtained_on=date(2025, 1, 1),
            expires_on=date(2026, 12, 1),
            alerts_sent=[60],
        ),
        actor=manager_user,
    )
    row.issuing_body = "APAVE"
    certifications.save_certification(row, actor=manager_user)
    assert row.alerts_sent == [60]
    row.expires_on = date(2029, 12, 1)
    certifications.save_certification(row, actor=manager_user)
    assert row.alerts_sent == []


def test_only_managers_and_hr_write(b2v, technician, technician_user, team_leader_user):
    for user in (technician_user, team_leader_user):
        with pytest.raises(PermissionDenied):
            certifications.save_certification(
                Certification(
                    employee=technician, certification_type=b2v, obtained_on=date(2025, 1, 1)
                ),
                actor=user,
            )


def test_fitness_is_logged(technician, make_member, site):
    hr = make_member("hr", site)
    certifications.set_fitness(
        technician, status="FIT", valid_until=date(2027, 6, 1), viewer=hr, remote_addr=None
    )
    data = certifications.read_fitness(technician, viewer=hr, remote_addr="10.0.0.1")
    assert (data["status"], data["valid_until"]) == ("FIT", date(2027, 6, 1))
    actions = list(
        PersonalDataAccessLog.objects.filter(employee=technician).values_list("action", flat=True)
    )
    assert AccessAction.UPDATE in actions and AccessAction.VIEW in actions


def test_roles(make_member, site):
    manager = make_member("maintenance_manager", site)
    hr = make_member("hr", site)
    technician = make_member("technician", site)
    assert has_perm_somewhere(manager, "people.add_certification")
    assert has_perm_somewhere(hr, "people.change_medicalfitness")
    assert has_perm_somewhere(manager, "people.view_medicalfitness")
    assert not has_perm_somewhere(manager, "people.change_medicalfitness")
    assert has_perm_somewhere(technician, "people.view_certification")
    assert not has_perm_somewhere(technician, "people.view_medicalfitness")
    assert not has_perm_somewhere(make_member("management"), "people.view_medicalfitness")
