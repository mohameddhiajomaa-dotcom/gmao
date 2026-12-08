"""Lot 29.2 (E85) : API des analyses de Weibull, droits et portée par site."""

import pytest

from apps.reliability.models import WeibullAnalysis
from apps.reliability.tests.test_weibull import failure, history_from

pytestmark = pytest.mark.django_db
URL = "/api/v1/reliability/weibull/"


@pytest.fixture
def worn(machine, make_wo, org):
    """PR-400 : historique depuis 900 jours, 8 pannes à intervalles réguliers (usure)."""
    history_from(make_wo, 900)
    day = 880
    for gap in (95, 105, 100, 98, 102, 100, 97, 103):
        day -= gap
        failure(make_wo, org, day)
    return machine


def post(api_client, user, body):
    api_client.force_authenticate(user)
    return api_client.post(URL, body, format="json")


def test_create_machine_analysis(api_client, manager_user, worn):
    response = post(api_client, manager_user, {"asset": str(worn.pk)})
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["asset_code"], body["site_code"], body["asset_class"]) == ("PR-400", "SFX", None)
    assert body["method"] == "MLE"
    assert body["interpretation"] == "WEAR_OUT"
    assert body["failure_count"] == 7
    assert body["few_failures"] is True
    assert body["target_reliability"] == 0.9
    assert body["recommended_interval_hours"] > 0
    assert body["interval_days"] > 0
    assert len(body["points"]) == 7
    assert set(body["points"][0]) == {"t", "f"}
    assert body["machines"] == ["PR-400"]
    assert body["created_by_name"]


def test_create_type_analysis_needs_a_site(api_client, manager_user, press, worn):
    response = post(api_client, manager_user, {"asset_class": str(press.pk)})
    assert response.status_code == 400
    assert "site" in response.json()["errors"]
    response = post(
        api_client,
        manager_user,
        {"asset_class": str(press.pk), "site": str(worn.site_id), "method": "RANK_REGRESSION"},
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["asset"], body["asset_class_name"], body["method"]) == (
        None,
        "Presse",
        "RANK_REGRESSION",
    )
    assert body["r_squared"] is not None


def test_too_few_failures_is_400_with_count(api_client, manager_user, machine):
    response = post(api_client, manager_user, {"asset": str(machine.pk)})
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "weibull_too_few_failures"
    assert body["errors"]["complete"] == ["0"]


def test_target_reliability_bounds(api_client, manager_user, worn):
    for target in (0.3, 0.995):
        response = post(
            api_client, manager_user, {"asset": str(worn.pk), "target_reliability": target}
        )
        assert response.status_code == 400
    response = post(api_client, manager_user, {"asset": str(worn.pk), "target_reliability": 0.8})
    assert response.status_code == 201
    assert response.json()["target_reliability"] == 0.8


def test_technician_reads_but_cannot_create(api_client, technician_user, manager_user, worn):
    created = post(api_client, manager_user, {"asset": str(worn.pk)}).json()
    api_client.force_authenticate(technician_user)
    assert [row["id"] for row in api_client.get(URL).json()["results"]] == [created["id"]]
    assert api_client.get(f"{URL}{created['id']}/").status_code == 200
    assert post(api_client, technician_user, {"asset": str(worn.pk)}).status_code == 403


def test_hse_and_requester_have_no_weibull(api_client, make_member, site, requester, worn):
    for user in (make_member("hse", site), requester):
        api_client.force_authenticate(user)
        assert api_client.get(URL).status_code == 403
        assert post(api_client, user, {"asset": str(worn.pk)}).status_code == 403


def test_for_asset_returns_machine_then_type_analyses(
    api_client, manager_user, press, component, worn
):
    type_analysis = post(
        api_client, manager_user, {"asset_class": str(press.pk), "site": str(worn.site_id)}
    ).json()
    machine_analysis = post(api_client, manager_user, {"asset": str(worn.pk)}).json()
    rows = api_client.get(URL, {"for_asset": str(component.pk)}).json()["results"]
    assert [row["id"] for row in rows] == [machine_analysis["id"], type_analysis["id"]]
    assert api_client.get(URL, {"asset": str(worn.pk)}).json()["count"] == 1
    assert api_client.get(URL, {"asset_class": str(press.pk)}).json()["count"] == 1


def test_other_site_is_hidden(api_client, make_member, other_site, manager_user, worn):
    created = post(api_client, manager_user, {"asset": str(worn.pk)}).json()
    stranger = make_member("planner", other_site)
    api_client.force_authenticate(stranger)
    assert api_client.get(URL).json()["results"] == []
    assert api_client.get(f"{URL}{created['id']}/").status_code == 404
    assert post(api_client, stranger, {"asset": str(worn.pk)}).status_code == 404
    assert WeibullAnalysis.objects.count() == 1
