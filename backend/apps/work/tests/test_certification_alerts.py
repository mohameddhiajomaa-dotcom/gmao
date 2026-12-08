"""Alertes 60 et 30 jours avant l'expiration d'une habilitation ou de l'aptitude (lot 14.2)."""

from datetime import date, timedelta

import pytest

from apps.core.models import EventType, Notification
from apps.people.models import Certification, CertificationType, MedicalFitness
from apps.people.services import certifications, employees

pytestmark = pytest.mark.django_db
TODAY = date(2026, 11, 17)


@pytest.fixture
def br(org):
    certifications.default_types(org)
    return CertificationType.objects.get(organisation=org, code="BR")


@pytest.fixture
def managed(technician, leader):
    technician.manager = leader
    technician.save()
    return technician


def certify(person, cert_type, expires):
    return Certification.objects.create(
        employee=person,
        certification_type=cert_type,
        obtained_on=date(2024, 1, 1),
        expires_on=expires,
    )


def alerts():
    return Notification.objects.filter(event_type=EventType.CERT_EXPIRING)


def test_alert_at_60_then_30_once_each(managed, br, technician_user):
    certify(managed, br, TODAY + timedelta(days=59))
    assert certifications.send_alerts(TODAY) == 1
    assert certifications.send_alerts(TODAY) == 0
    assert certifications.send_alerts(TODAY + timedelta(days=10)) == 0
    assert certifications.send_alerts(TODAY + timedelta(days=30)) == 1
    assert certifications.send_alerts(TODAY + timedelta(days=59)) == 1  # le jour même
    assert alerts().filter(recipient=technician_user).count() == 3


def test_alert_goes_to_person_and_manager(managed, br, technician_user, team_leader_user):
    certify(managed, br, TODAY + timedelta(days=20))
    certifications.send_alerts(TODAY)
    assert set(alerts().values_list("recipient", flat=True)) == {
        technician_user.pk,
        team_leader_user.pk,
    }
    assert "BR" in alerts().first().title


def test_inactive_or_deleted_are_skipped(managed, other_technician, br):
    employees.deactivate(managed)
    certify(managed, br, TODAY + timedelta(days=20))
    deleted = certify(other_technician, br, TODAY + timedelta(days=20))
    deleted.delete()
    assert certifications.send_alerts(TODAY) == 0


def test_missing_accounts_do_not_fail(make_employee, br):
    person = make_employee("X0001", "Sans", "Compte")
    certify(person, br, TODAY + timedelta(days=20))
    assert certifications.send_alerts(TODAY) == 1
    assert not alerts().exists()


def test_fitness_alert(managed, technician_user):
    MedicalFitness.objects.create(
        employee=managed, status="FIT", valid_until=TODAY + timedelta(days=45)
    )
    assert certifications.send_alerts(TODAY) == 1
    assert "Aptitude" in alerts().get(recipient=technician_user).title
