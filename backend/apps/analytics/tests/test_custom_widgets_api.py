"""API des widgets sur mesure et intégration à l'accueil (bloc 4.1, E67)."""

import pytest

from apps.analytics.models import CustomWidget

pytestmark = pytest.mark.django_db
URL = "/api/v1/custom-widgets/"
BODY = {
    "name": "OT par priorité",
    "resource": "work_orders",
    "display": "BREAKDOWN",
    "group_by": "priority",
    "where": {"op": "and", "rules": []},
}


def test_create_preview_data_and_dashboard(api_client, admin, make_work_order, machine):
    make_work_order(machine, state="APPROVED")
    api_client.force_authenticate(admin)
    preview = api_client.post(URL + "preview/", BODY, format="json")
    assert preview.status_code == 200, preview.content
    assert preview.json()["total"] == 1
    created = api_client.post(URL, BODY, format="json")
    assert created.status_code == 201, created.content
    pk = created.json()["id"]
    assert created.json()["is_owner"] is True
    data = api_client.get(f"{URL}{pk}/data/").json()
    assert data["values"][0]["value"] == 1
    codes = [row["code"] for row in api_client.get("/api/v1/dashboard/").json()["widgets"]]
    assert f"custom:{pk}" in codes
    layout = [{"code": f"custom:{pk}", "visible": True}]
    saved = api_client.put("/api/v1/dashboard/layout/", {"widgets": layout}, format="json")
    assert saved.status_code == 200, saved.content
    api_client.delete(f"{URL}{pk}/")
    codes = [row["code"] for row in api_client.get("/api/v1/dashboard/").json()["widgets"]]
    assert f"custom:{pk}" not in codes


def test_invalid_definition_is_refused(api_client, admin):
    api_client.force_authenticate(admin)
    response = api_client.post(URL, {**BODY, "group_by": "title"}, format="json")
    assert response.status_code == 400
    assert "group_by" in response.json()["errors"]
    bad_where = {**BODY, "where": {"op": "and", "rules": [{"field": "nope", "operator": "in"}]}}
    assert api_client.post(URL + "preview/", bad_where, format="json").status_code == 400


def test_shared_widget_is_read_only_for_others(api_client, admin, make_member, site, org):
    row = CustomWidget.objects.create(
        organisation=org,
        owner=admin,
        name="Partagé",
        resource="work_orders",
        display="COUNT",
        is_shared=True,
    )
    private = CustomWidget.objects.create(
        organisation=org, owner=admin, name="Privé", resource="work_orders", display="COUNT"
    )
    other = make_member("planner", site)
    api_client.force_authenticate(other)
    names = [item["name"] for item in api_client.get(URL).json()["results"]]
    assert names == ["Partagé"]
    assert api_client.patch(f"{URL}{row.pk}/", {"name": "X"}, format="json").status_code == 403
    assert api_client.get(f"{URL}{private.pk}/").status_code == 404
    assert api_client.get(f"{URL}{row.pk}/data/").status_code == 200
