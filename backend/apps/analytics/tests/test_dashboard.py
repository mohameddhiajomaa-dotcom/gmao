import pytest

from apps.core.models import SiteMembership
from apps.core.tests.factories import grant

pytestmark = pytest.mark.django_db
URL = "/api/v1/dashboard/"
MANAGER = [
    "requests_to_triage",
    "pending_approvals",
    "purchase_request_approvals",
    "failures_to_classify",
    "overdue_work_orders",
    "stopped_machines",
    "site_kpis",
    "month_costs",
    "on_call",  # lot 13.2
    "expiring_certifications",  # lot 14.2
    "component_life",  # lot 15
    "pm_this_week",  # lot 16.1
    "parameter_approvals",  # lot 19.2
    "parameter_alerts",  # lot 19.2
    "training_needs",  # lot 19.2
    "rotable_repairs",  # lot 20.2
    "open_incidents",  # lot 26.4
    "fmea_actions",  # lot 26.4
    "open_alerts",  # lot 27.1
    "machine_health",  # lot 28
    "predictive",  # lot 29.1
]


def layout(api_client, user):
    api_client.force_authenticate(user)
    response = api_client.get(URL)
    assert response.status_code == 200, response.data
    return response.json()["widgets"]


def visible(rows):
    return [row["code"] for row in rows if row["visible"]]


def save(api_client, user, widgets):
    api_client.force_authenticate(user)
    return api_client.put(URL + "layout/", {"widgets": widgets}, format="json")


def test_technician_defaults(api_client, make_member, make_employee, site):
    user = make_member("technician", site)
    make_employee("M0001", "Amine", "Mansour", user=user)
    rows = layout(api_client, user)
    assert visible(rows) == [
        "my_work_orders",
        "my_time",
        "on_call",
        "expiring_certifications",
    ]
    assert all(row["title"] for row in rows)


def test_technician_without_employee_record(api_client, make_member, site):
    codes = [row["code"] for row in layout(api_client, make_member("technician", site))]
    assert "my_work_orders" not in codes
    assert "my_time" not in codes


def test_requester_defaults(api_client, make_member, site):
    assert visible(layout(api_client, make_member("requester", site))) == ["my_requests"]


def test_buyer_defaults(api_client, make_member, site):
    """Lot 12.2 : l'acheteur a ses widgets (auparavant aucun, avec un message d'attente)."""
    assert visible(layout(api_client, make_member("buyer", site))) == [
        "purchase_requests_to_process",
        "rfqs_in_progress",  # lot 21.1
        "late_orders",
        "supply_risks",
    ]


def test_manager_defaults(api_client, make_member, site):
    rows = layout(api_client, make_member("maintenance_manager", site))
    assert visible(rows) == MANAGER
    # Les autres widgets accessibles sont proposés, masqués.
    assert "wo_by_status" in [row["code"] for row in rows if not row["visible"]]


def test_roles_are_merged_without_duplicates(
    api_client, make_member, make_employee, make_team, site
):
    user = make_member("team_leader", site)
    grant(user, "technician", site)
    make_team("EQ1", make_employee("M0002", "Hichem", "Jlassi", user=user))
    assert visible(layout(api_client, user)) == [
        "team_work_orders",
        "my_work_orders",
        "my_time",
        "overdue_work_orders",
        "on_call",
        "expiring_certifications",
        "pm_this_week",
        "timesheets_to_validate",  # lot 24.2
        "open_alerts",  # lot 27.1
    ]


def test_roles_on_two_sites(api_client, make_member, site, other_site):
    user = make_member("maintenance_manager", site)
    grant(user, "requester", other_site)
    assert visible(layout(api_client, user)) == [*MANAGER, "my_requests"]


def test_saved_layout_receives_the_new_role_widgets(api_client, make_member, site):
    """Lot 12.2 : une disposition enregistrée garde ses choix ; les nouveaux widgets du modèle
    du rôle s'ajoutent, visibles."""
    user = make_member("storekeeper", site)
    assert (
        save(api_client, user, [{"code": "parts_to_prepare", "visible": False}]).status_code == 200
    )
    rows = layout(api_client, user)
    assert rows[0]["code"] == "parts_to_prepare" and rows[0]["visible"] is False
    assert visible(rows) == ["stock_alerts", "expected_receipts", "counts_to_do", "rotable_repairs"]


def test_saved_layout_hides_and_reorders(api_client, make_member, site):
    user = make_member("maintenance_manager", site)
    response = save(
        api_client,
        user,
        [{"code": "overdue_work_orders", "visible": True}, {"code": "site_kpis", "visible": False}],
    )
    assert response.status_code == 200, response.data
    rows = layout(api_client, user)
    assert rows[0]["code"] == "overdue_work_orders"
    assert "site_kpis" not in visible(rows)
    assert {"requests_to_triage", "month_costs"} <= set(visible(rows))


def test_unknown_widget_refused(api_client, make_member, site):
    response = save(
        api_client, make_member("maintenance_manager", site), [{"code": "nope", "visible": True}]
    )
    assert response.status_code == 400
    assert "widgets" in response.json()["errors"]


def test_inaccessible_widget_refused(api_client, make_member, site):
    response = save(
        api_client, make_member("requester", site), [{"code": "site_kpis", "visible": True}]
    )
    assert response.status_code == 400


def test_duplicate_refused(api_client, make_member, site):
    response = save(
        api_client,
        make_member("maintenance_manager", site),
        [{"code": "site_kpis", "visible": True}, {"code": "site_kpis", "visible": False}],
    )
    assert response.status_code == 400


def test_saved_widget_no_longer_available(api_client, make_member, site):
    user = make_member("maintenance_manager", site)
    assert (
        save(api_client, user, [{"code": "pending_approvals", "visible": True}]).status_code == 200
    )
    SiteMembership.objects.filter(user=user).delete()
    grant(user, "requester", site)
    user = type(user).objects.get(pk=user.pk)  # une requête recharge l'utilisateur et ses droits
    rows = layout(api_client, user)
    assert "pending_approvals" not in [row["code"] for row in rows]
    assert visible(rows) == ["my_requests"]


def test_reset_restores_the_role_defaults(api_client, make_member, site):
    user = make_member("maintenance_manager", site)
    save(api_client, user, [{"code": "site_kpis", "visible": False}])
    api_client.force_authenticate(user)
    assert api_client.delete(URL + "layout/").status_code == 204
    assert visible(layout(api_client, user)) == MANAGER
