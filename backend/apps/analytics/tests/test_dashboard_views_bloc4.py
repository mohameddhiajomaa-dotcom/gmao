"""Vue de mon rôle masquable, vue d'arrivée (bloc 4.2, E68)."""

import pytest

pytestmark = pytest.mark.django_db
URL = "/api/v1/dashboard/"


def _view(api_client, name):
    response = api_client.post(URL + "views/", {"name": name, "widgets": []}, format="json")
    assert response.status_code == 201, response.content
    return response.json()["id"]


def test_role_view_can_be_hidden_only_with_a_named_view(api_client, admin):
    api_client.force_authenticate(admin)
    refused = api_client.put(URL + "role-view/", {"hidden": True}, format="json")
    assert refused.status_code == 400
    _view(api_client, "Atelier")
    api_client.put(URL + "active-view/", {"view": None}, format="json")
    hidden = api_client.put(URL + "role-view/", {"hidden": True}, format="json")
    assert hidden.status_code == 200, hidden.content
    body = hidden.json()
    assert body["role_view_hidden"] is True
    assert body["active_view"] is not None  # on ne reste pas sur une vue masquée
    restored = api_client.put(URL + "role-view/", {"hidden": False}, format="json").json()
    assert restored["role_view_hidden"] is False


def test_home_view_is_unique_and_opens_on_arrival(api_client, admin):
    api_client.force_authenticate(admin)
    first = _view(api_client, "Atelier")
    second = _view(api_client, "Direction")
    api_client.put(f"{URL}views/{first}/", {"is_home": True}, format="json")
    api_client.put(f"{URL}views/{second}/", {"is_home": True}, format="json")
    body = api_client.get(URL).json()
    homes = [view["id"] for view in body["views"] if view["is_home"]]
    assert homes == [second]
    api_client.put(URL + "active-view/", {"view": first}, format="json")
    assert api_client.get(URL).json()["active_view"] == first
    assert api_client.get(URL, {"arrive": "1"}).json()["active_view"] == second


def test_deleting_the_last_view_restores_the_role_view(api_client, admin):
    api_client.force_authenticate(admin)
    only = _view(api_client, "Atelier")
    api_client.put(URL + "role-view/", {"hidden": True}, format="json")
    api_client.delete(f"{URL}views/{only}/")
    body = api_client.get(URL).json()
    assert body["role_view_hidden"] is False
    assert body["active_view"] is None
