"""Lot 24.3 (E79) : export et anonymisation des données d'une personne (SPEC 9.12, règle 17)."""

import json
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.models import AuditLogEntry, Comment, Document, LookupValue
from apps.people.models import (
    EmergencyContact,
    Employee,
    EmployeeRate,
    PersonalDataAccessLog,
    PpeIssue,
)
from apps.people.services import employees, safety
from apps.work.models import TimeEntry, WorkOrder
from apps.work.services import labor, privacy

pytestmark = pytest.mark.django_db


@pytest.fixture
def hr(make_member, site):
    return make_member("hr", site)


@pytest.fixture
def leaver(make_employee, technician_user, org, admin, make_wo):
    person = make_employee(
        "M0040",
        "Mounir",
        "Ben Amor",
        user=technician_user,
        work_phone="+216 98 000 000",
        work_email="mounir@example.tn",
        hire_date=date(2019, 3, 1),
    )
    EmergencyContact.objects.create(employee=person, full_name="Leila Ben Amor", phone="+216 22")
    EmployeeRate.objects.create(
        employee=person, hourly_cost=Decimal("18"), valid_from=date(2025, 1, 1)
    )
    gloves = LookupValue.objects.get(organisation=org, domain="ppe", code="GANTS")
    safety.issue_ppe(person, ppe_type=gloves, actor=admin, size="9")
    started = timezone.now() - timedelta(days=30)
    work_order = make_wo()
    TimeEntry.objects.create(
        work_order=work_order,
        employee=person,
        started_at=started,
        ended_at=started + timedelta(hours=2),
        hours=Decimal(2),
        cost=Decimal("36"),
        hourly_rate=Decimal("18"),
    )
    WorkOrder.objects.filter(pk=work_order.pk).update(signed_by_name="Mounir Ben Amor")
    target = {"content_type": ContentType.objects.get_for_model(Employee), "object_id": person.pk}
    Comment.objects.create(
        organisation=org, site=person.site, author=admin, body="Très bon élément", **target
    )
    Document.objects.create(
        organisation=org,
        site=person.site,
        kind="OTHER",
        title="Contrat",
        file=SimpleUploadedFile("contrat.pdf", b"%PDF-1.4"),
        original_name="contrat.pdf",
        mime_type="application/pdf",
        size_bytes=8,
        **target,
    )
    return person


def test_export_is_complete_logged_and_restricted(api_client, hr, leaver, make_member, site):
    with pytest.raises(PermissionDenied):
        privacy.export(leaver, viewer=make_member("planner"))
    data = privacy.export(leaver, viewer=hr)
    assert data["employee"]["employee_number"] == "M0040"
    assert data["emergency_contact"]["full_name"] == "Leila Ben Amor"
    assert data["individual_rates"][0]["hourly_cost"] == "18.000"
    assert data["ppe"][0]["size"] == "9"
    assert data["time_entries"][0]["hours"] == "2.00" and "cost" not in data["time_entries"][0]
    assert PersonalDataAccessLog.objects.filter(employee=leaver, action="EXPORT").exists()
    api_client.force_authenticate(hr)
    response = api_client.get(f"/api/v1/employees/{leaver.pk}/export/")
    assert response.status_code == 200
    assert "attachment" in response["Content-Disposition"]
    assert json.loads(response.content)["employee"]["last_name"] == "Ben Amor"


def test_anonymize_preconditions(hr, leaver, technician_user):
    with pytest.raises(BusinessRuleError):
        privacy.anonymize(leaver, actor=hr, confirmation="M0040")  # encore active
    employees.deactivate(leaver, actor=hr)
    with pytest.raises(ValidationError):
        privacy.anonymize(leaver, actor=hr, confirmation="M0041")
    with pytest.raises(PermissionDenied):
        privacy.anonymize(leaver, actor=technician_user, confirmation="M0040")


def test_anonymize_effects(hr, leaver, technician_user, org):
    from apps.people.models import Certification, CertificationType
    from apps.people.services import certifications

    certifications.default_types(org)
    certifications.save_certification(
        Certification(
            employee=leaver,
            certification_type=CertificationType.objects.get(organisation=org, code="BR"),
            number="CERT-4471",
            obtained_on=date(2025, 5, 2),
        ),
        actor=hr,
    )
    employees.deactivate(leaver, actor=hr)
    entry = TimeEntry.objects.get(employee=leaver)
    old_email = technician_user.email
    other = AuditLogEntry.objects.create(
        organisation=org,
        content_type=ContentType.objects.get_for_model(WorkOrder),
        object_pk=str(entry.work_order_id),
        object_repr=entry.work_order.code,
        action="UPDATE",
        changes={"priority": [3, 1], "lead_employee": [None, "M0040 — Mounir Ben Amor"]},
    )
    from apps.core.models import Notification

    Notification.objects.create(
        recipient=hr, event_type="CERT_EXPIRING", title="Habilitation de Mounir Ben Amor"
    )
    privacy.anonymize(leaver, actor=hr, confirmation="M0040")
    leaver.refresh_from_db()
    assert leaver.anonymized_at is not None and leaver.first_name == "Anonyme"
    assert leaver.employee_number.startswith("ANON-") and "Ben Amor" not in leaver.full_name
    assert (leaver.work_phone, leaver.work_email, leaver.hire_date, leaver.user_id) == (
        "",
        "",
        None,
        None,
    )
    technician_user.refresh_from_db()
    assert not technician_user.is_active and technician_user.email.endswith("@invalid")
    assert not technician_user.has_usable_password() and technician_user.last_name == ""
    assert not EmergencyContact.objects.filter(employee=leaver).exists()
    assert not EmployeeRate.objects.filter(employee=leaver).exists()
    assert PpeIssue.objects.get(employee=leaver).size == ""
    assert not Comment.all_objects.filter(object_id=leaver.pk).exists()
    assert not Document.all_objects.filter(object_id=leaver.pk).exists()
    assert not WorkOrder.objects.filter(signed_by_name="Mounir Ben Amor").exists()
    everything = AuditLogEntry.objects.filter(organisation=leaver.organisation)
    assert "Ben Amor" not in str(list(everything.values_list("changes", "object_repr")))
    assert "CERT-4471" not in str(list(everything.values_list("changes", flat=True)))
    assert old_email not in str(list(everything.values_list("changes", "object_repr")))
    other.refresh_from_db()
    assert other.changes == {"priority": [3, 1], "lead_employee": [None, str(leaver)]}
    assert Notification.objects.get(recipient=hr).title == f"Habilitation de {leaver.full_name}"
    assert PersonalDataAccessLog.objects.filter(employee=leaver, action="ANONYMIZE").exists()
    entry.refresh_from_db()
    assert entry.hours == Decimal("2.00") and entry.cost == Decimal("36.000")
    labor.revalue(TimeEntry.objects.all())
    entry.refresh_from_db()
    assert entry.cost == Decimal("36.000")
    with pytest.raises(BusinessRuleError):
        privacy.anonymize(leaver, actor=hr, confirmation=leaver.employee_number)
