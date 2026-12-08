"""Vues nommées de l'accueil et vue active (E43, tâche 3)."""

import pytest

from apps.analytics.services import dashboard

pytestmark = pytest.mark.django_db
URL = "/api/v1/dashboard/"
EMPTY = {"sites": [], "families": [], "machines": [], "period": "", "from": None, "to": None}


def by_code(body):
    return {row["code"]: row for row in body["widgets"]}


def presses(site, period="last_3_months"):
    return [
        {
            "code": "site_kpis",
            "visible": True,
            "filters": {"sites": [str(site.pk)], "period": period},
        },
        {"code": "overdue_work_orders", "visible": False, "filters": {}},
    ]


def test_default_view_is_unchanged(api_client, admin):
    api_client.force_authenticate(admin)
    body = api_client.get(URL).json()
    assert body["views"] == [] and body["active_view"] is None
    widgets = by_code(body)
    assert widgets["site_kpis"]["fields"] == ["site", "family", "machine", "period"]
    assert widgets["site_kpis"]["filters"] == EMPTY
    assert widgets["site_kpis"]["visible"] is True
    assert widgets["parts_to_prepare"]["fields"] == ["site", "machine"]


def test_save_as_creates_and_activates(api_client, admin, site):
    api_client.force_authenticate(admin)
    response = api_client.post(
        URL + "views/", {"name": "Presses Sfax", "widgets": presses(site)}, format="json"
    )
    assert response.status_code == 201, response.json()
    created = response.json()
    body = api_client.get(URL).json()
    assert body["active_view"] == created["id"]
    assert body["views"] == [{"id": created["id"], "name": "Presses Sfax", "is_home": False}]
    codes = [row["code"] for row in body["widgets"]]
    assert codes[:2] == ["site_kpis", "overdue_work_orders"]
    widgets = by_code(body)
    assert widgets["site_kpis"]["filters"]["sites"] == [str(site.pk)]
    assert widgets["site_kpis"]["filters"]["period"] == "last_3_months"
    assert widgets["overdue_work_orders"]["visible"] is False
    assert all(not row["visible"] for row in body["widgets"][2:])  # cartes absentes : masquées


def test_save_overwrites_the_view(api_client, admin, site):
    api_client.force_authenticate(admin)
    view = api_client.post(
        URL + "views/", {"name": "Presses Sfax", "widgets": presses(site)}, format="json"
    ).json()
    response = api_client.put(
        f"{URL}views/{view['id']}/",
        {"widgets": presses(site, "last_12_months")},
        format="json",
    )
    assert response.status_code == 200, response.json()
    assert by_code(api_client.get(URL).json())["site_kpis"]["filters"]["period"] == "last_12_months"
    api_client.put(f"{URL}views/{view['id']}/", {"name": "Sfax 12 mois"}, format="json")
    body = api_client.get(URL).json()
    assert body["views"] == [{"id": view["id"], "name": "Sfax 12 mois", "is_home": False}]
    assert by_code(body)["site_kpis"]["filters"]["period"] == "last_12_months"


def test_view_names_are_unique_per_user(api_client, admin, make_member, site):
    api_client.force_authenticate(admin)
    assert (
        api_client.post(
            URL + "views/", {"name": "Presses Sfax", "widgets": []}, format="json"
        ).status_code
        == 201
    )
    for name in ("presses sfax", "Vue par défaut", "", "x" * 81):
        response = api_client.post(URL + "views/", {"name": name, "widgets": []}, format="json")
        assert response.status_code == 400, name
    api_client.force_authenticate(make_member("maintenance_manager"))
    assert (
        api_client.post(
            URL + "views/", {"name": "Presses Sfax", "widgets": []}, format="json"
        ).status_code
        == 201
    )


def test_twenty_views_at_most(api_client, admin):
    for index in range(dashboard.MAX_VIEWS):
        dashboard.create_view(admin, f"Vue {index}", [])
    api_client.force_authenticate(admin)
    response = api_client.post(
        URL + "views/", {"name": "Une de trop", "widgets": []}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "too_many_views"


def test_forged_filter_is_refused_on_save(api_client, make_member, site, other_site):
    manager = make_member("maintenance_manager", site)
    api_client.force_authenticate(manager)
    widgets = [{"code": "site_kpis", "visible": True, "filters": {"sites": [str(other_site.pk)]}}]
    response = api_client.post(
        URL + "views/", {"name": "Sousse", "widgets": widgets}, format="json"
    )
    assert response.status_code == 400


def test_switching_back_to_default_keeps_its_layout(api_client, admin, site):
    api_client.force_authenticate(admin)
    default = api_client.get(URL).json()["widgets"]
    hidden = [{"code": row["code"], "visible": row["code"] != "wo_by_status"} for row in default]
    api_client.put(URL + "layout/", {"widgets": hidden}, format="json")
    api_client.post(
        URL + "views/", {"name": "Presses Sfax", "widgets": presses(site)}, format="json"
    )
    response = api_client.put(URL + "active-view/", {"view": None}, format="json")
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["active_view"] is None
    assert by_code(body)["wo_by_status"]["visible"] is False
    assert by_code(body)["site_kpis"]["filters"] == EMPTY


def test_stale_values_are_dropped_on_read(api_client, admin, machine):
    api_client.force_authenticate(admin)
    widgets = [
        {"code": "overdue_work_orders", "visible": True, "filters": {"machines": [str(machine.pk)]}}
    ]
    api_client.post(URL + "views/", {"name": "M1", "widgets": widgets}, format="json")
    machine.delete(user=None)
    body = api_client.get(URL).json()
    assert by_code(body)["overdue_work_orders"]["filters"]["machines"] == []


def test_another_users_view_is_not_found(api_client, admin, make_member):
    view = dashboard.create_view(admin, "Ma vue", [])
    api_client.force_authenticate(make_member("maintenance_manager"))
    assert (
        api_client.put(f"{URL}views/{view.pk}/", {"name": "À moi"}, format="json").status_code
        == 404
    )
    assert api_client.delete(f"{URL}views/{view.pk}/").status_code == 404
    assert (
        api_client.put(URL + "active-view/", {"view": str(view.pk)}, format="json").status_code
        == 404
    )


def test_layout_put_does_not_touch_named_views(api_client, admin, site):
    api_client.force_authenticate(admin)
    view = api_client.post(
        URL + "views/", {"name": "Presses Sfax", "widgets": presses(site)}, format="json"
    ).json()
    api_client.put(URL + "active-view/", {"view": None}, format="json")
    default = api_client.get(URL).json()["widgets"]
    api_client.put(
        URL + "layout/",
        {
            "widgets": [
                {"code": row["code"], "visible": row["code"] != "site_kpis"} for row in default
            ]
        },
        format="json",
    )
    body = api_client.put(URL + "active-view/", {"view": view["id"]}, format="json").json()
    assert by_code(body)["site_kpis"]["visible"] is True
    assert body["active_view"] == view["id"]


def test_deleting_the_active_view_returns_to_default(api_client, admin, site):
    api_client.force_authenticate(admin)
    view = api_client.post(
        URL + "views/", {"name": "Presses Sfax", "widgets": presses(site)}, format="json"
    ).json()
    assert api_client.delete(f"{URL}views/{view['id']}/").status_code == 204
    body = api_client.get(URL).json()
    assert body["active_view"] is None and body["views"] == []
