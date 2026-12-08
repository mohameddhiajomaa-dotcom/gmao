"""Lot 23.1 (E78) : accueils sécurité dans « Habilitations à renouveler », « EPI à renouveler »,
modèles d'accueil RH et HSE."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.analytics.widgets import ROLE_DEFAULTS
from apps.core.models import LookupValue
from apps.people.models import SafetyInduction
from apps.people.services import safety

pytestmark = pytest.mark.django_db


def widget(api_client, user, code):
    api_client.force_authenticate(user)
    response = api_client.get(f"/api/v1/dashboard/widgets/{code}/")
    assert response.status_code == 200, response.content
    return response.json()


def test_expiring_certifications_counts_inductions(api_client, make_member, site, technician):
    today = timezone.localdate()
    SafetyInduction.objects.create(
        employee=technician,
        site=site,
        completed_on=today - timedelta(days=360),
        valid_until=today + timedelta(days=10),
    )
    body = widget(api_client, make_member("hr", site), "expiring_certifications")
    assert [(row["kind"], row["title"]) for row in body["items"]] == [
        ("induction", "Amine Mansour")
    ]


def test_ppe_renewals_widget(
    api_client, make_member, site, technician, other_technician, org, admin
):
    today = timezone.localdate()
    gloves = LookupValue.objects.get(organisation=org, domain="ppe", code="GANTS")
    helmet = LookupValue.objects.get(organisation=org, domain="ppe", code="CASQUE")
    safety.issue_ppe(
        technician,
        ppe_type=gloves,
        actor=admin,
        renewal_due_on=today - timedelta(days=2),
        issued_on=today - timedelta(days=400),
    )
    safety.issue_ppe(
        other_technician,
        ppe_type=helmet,
        actor=admin,
        renewal_due_on=today + timedelta(days=20),
        issued_on=today - timedelta(days=300),
    )
    safety.issue_ppe(technician, ppe_type=helmet, actor=admin)  # dans un an : absent
    body = widget(api_client, make_member("hse", site), "ppe_renewals")
    assert [(row["title"], row["overdue"]) for row in body["items"]] == [
        ("Amine Mansour", True),
        ("Bilel Haddad", False),
    ]
    assert body["items"][0]["kind"] == "employee"
    assert {row["key"]: row["value"] for row in body["values"]} == {"late": 1, "within_30": 1}


def test_hr_and_hse_default_layouts():
    assert ROLE_DEFAULTS["hr"][:3] == ["expiring_certifications", "ppe_renewals", "training_needs"]
    assert ROLE_DEFAULTS["hse"] == [
        "open_incidents",  # lot 26.4
        "ppe_renewals",
        "expiring_certifications",
    ]
