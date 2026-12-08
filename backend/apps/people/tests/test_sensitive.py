from datetime import date
from decimal import Decimal

import pytest

from apps.core.models import AuditLogEntry, Role
from apps.core.rbac import has_perm_somewhere, sync_system_roles
from apps.core.system_roles import SENSITIVE_PERMISSIONS
from apps.people.models import EmergencyContact, PersonalDataAccessLog, Team
from apps.people.services import rates, sensitive, teams

pytestmark = pytest.mark.django_db

URL = "/api/v1/employees/{}/sensitive/"
LOG = "/api/v1/employees/{}/access-log/"
CONTACT = {"full_name": "Salma Ben Ali", "relationship": "Épouse", "phone": "+216 98 000 111"}


@pytest.fixture
def team(site, make_member, make_employee, titles):
    """Un chef d'équipe (compte lié) et son équipe, dont le technicien fait partie."""
    account = make_member("team_leader", site=site)
    chief = make_employee("M0010", "Sami", "Gharbi", job_title=titles["CHEF"], user=account)
    return {
        "account": account,
        "team": teams.save_team(Team(site=site, code="EQ-MEC", name="Mécanique", leader=chief)),
    }


@pytest.fixture
def technician(make_employee, team):
    return make_employee("M0011", team=team["team"])


def logs():
    return list(
        PersonalDataAccessLog.objects.order_by("id").values_list(
            "viewer", "action", "fields", "remote_addr"
        )
    )


def test_hr_records_a_contact_the_manager_reads_it_and_both_are_logged(
    api_client, make_member, technician
):
    hr = make_member("hr")
    api_client.force_authenticate(hr)
    url = URL.format(technician.id)
    response = api_client.patch(
        url, {"emergency_contact": CONTACT}, format="json", REMOTE_ADDR="10.0.0.5"
    )
    assert response.status_code == 200, response.json()
    assert response.json()["emergency_contact"] == CONTACT
    manager = make_member("maintenance_manager")
    api_client.force_authenticate(manager)
    response = api_client.get(url, REMOTE_ADDR="10.0.0.6")
    assert (response.status_code, response.json()["emergency_contact"]) == (200, CONTACT)
    assert api_client.patch(url, {"emergency_contact": None}, format="json").status_code == 403
    assert logs() == [
        (
            hr.id,
            "UPDATE",
            [
                "emergency_contact.full_name",
                "emergency_contact.relationship",
                "emergency_contact.phone",
            ],
            "10.0.0.5",
        ),
        (manager.id, "VIEW", ["emergency_contact"], "10.0.0.6"),
    ]


def test_refused_reads_are_not_logged(api_client, make_member, team, technician):
    for account in (team["account"], make_member("management")):
        api_client.force_authenticate(account)
        assert api_client.get(f"/api/v1/employees/{technician.id}/").status_code == 200
        assert api_client.get(URL.format(technician.id)).status_code == 403
    assert logs() == []


def test_sensitive_values_stay_out_of_the_audit_log(api_client, make_member, technician):
    api_client.force_authenticate(make_member("hr"))
    api_client.patch(URL.format(technician.id), {"emergency_contact": CONTACT}, format="json")
    assert EmergencyContact.objects.count() == 1
    assert all("98 000 111" not in str(entry.changes) for entry in AuditLogEntry.objects.all())
    assert not AuditLogEntry.objects.filter(content_type__model="emergencycontact").exists()


def test_management_holds_no_sensitive_permission(make_member):
    sync_system_roles()
    role = Role.objects.get(organisation=None, code="management")
    codenames = [perm.split(".")[1] for perm in SENSITIVE_PERMISSIONS]
    assert not role.permissions.filter(codename__in=codenames).exists()
    assert role.permissions.filter(codename="view_employee").exists()
    director = make_member("management")
    assert not any(has_perm_somewhere(director, perm) for perm in SENSITIVE_PERMISSIONS)


def test_hr_reads_the_access_log_the_manager_does_not(api_client, make_member, technician):
    hr = make_member("hr")
    sensitive.log_access(
        viewer=hr, employee=technician, action="VIEW", fields=["emergency_contact"]
    )
    api_client.force_authenticate(hr)
    rows = api_client.get(LOG.format(technician.id)).json()["results"]
    assert [(row["viewer_name"], row["action"], row["fields"]) for row in rows] == [
        (hr.full_name, "VIEW", ["emergency_contact"])
    ]
    assert set(rows[0]) == {"id", "viewer_name", "action", "fields", "remote_addr", "at"}
    api_client.force_authenticate(make_member("maintenance_manager"))
    assert api_client.get(LOG.format(technician.id)).status_code == 403


def test_individual_rates_are_logged(api_client, admin, technician):
    rates.add_employee_rate(technician, hourly_cost=Decimal("21"), valid_from=date(2026, 1, 1))
    api_client.force_authenticate(admin)
    url = f"/api/v1/employees/{technician.id}/rates/"
    api_client.get(url, REMOTE_ADDR="10.0.0.7")
    api_client.post(url, {"hourly_cost": "22.000", "valid_from": "2027-01-01"}, format="json")
    assert [(row[1], row[2]) for row in logs()] == [
        ("VIEW", ["hourly_rate"]),
        ("UPDATE", ["hourly_rate"]),
    ]
    assert logs()[0][3] == "10.0.0.7"


def test_clearing_the_three_fields_removes_the_contact(api_client, make_member, technician):
    api_client.force_authenticate(make_member("hr"))
    url = URL.format(technician.id)
    api_client.patch(url, {"emergency_contact": CONTACT}, format="json")
    empty = {"full_name": "", "relationship": "", "phone": ""}
    response = api_client.patch(url, {"emergency_contact": empty}, format="json")
    assert (response.status_code, response.json()["emergency_contact"]) == (200, None)
    assert EmergencyContact.objects.count() == 0
    assert logs()[-1][1:3] == ("UPDATE", ["emergency_contact"])


def test_a_contact_needs_a_name_and_a_phone(api_client, make_member, technician):
    api_client.force_authenticate(make_member("hr"))
    contact = {"full_name": "Salma Ben Ali", "relationship": "", "phone": ""}
    response = api_client.patch(
        URL.format(technician.id), {"emergency_contact": contact}, format="json"
    )
    assert response.status_code == 400
    assert set(response.json()["errors"]) == {"phone"}
    assert logs() == []


def test_audit_47_an_unknown_rate_is_not_logged(api_client, admin, technician):
    api_client.force_authenticate(admin)
    url = f"/api/v1/employees/{technician.id}/rates/01a1e9cf-0000-7000-8000-000000000000/"
    assert api_client.get(url).status_code == 404
    assert logs() == []


def test_audit_49_a_partial_contact_keeps_the_relationship(api_client, make_member, technician):
    api_client.force_authenticate(make_member("hr"))
    url = URL.format(technician.id)
    api_client.patch(url, {"emergency_contact": CONTACT}, format="json")
    partial = {"full_name": CONTACT["full_name"], "phone": "+216 98 000 000"}
    response = api_client.patch(url, {"emergency_contact": partial}, format="json")
    assert response.status_code == 200
    assert response.json()["emergency_contact"]["relationship"] == CONTACT["relationship"]
