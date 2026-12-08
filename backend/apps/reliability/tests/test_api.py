"""Lot 22.1 (E77) : API des AMDEC, de la grille et des modes de défaillance."""

import pytest

from apps.reliability.services import fmeas

pytestmark = pytest.mark.django_db
URL = "/api/v1/fmeas/"


def call(api_client, user, method, path, body=None):
    api_client.force_authenticate(user)
    return getattr(api_client, method)(path, body, format="json")


def test_planner_creates_rates_validates_and_converts(api_client, methods, machine, component):
    created = call(api_client, methods, "post", URL, {"asset": str(machine.pk), "title": "Presse"})
    assert created.status_code == 201, created.data
    fmea_id = created.data["id"]
    assert created.data["status"] == "DRAFT" and created.data["can_edit_analysis"] is True
    line = call(
        api_client,
        methods,
        "post",
        f"{URL}{fmea_id}/lines/",
        {
            "function": "Entraîner",
            "failure_mode": "Roulement dégradé",
            "severity": 3,
            "occurrence": 3,
            "detection": 3,
            "recommended_action": "Analyse vibratoire trimestrielle",
        },
    )
    assert line.status_code == 201, line.data
    assert (line.data["criticality"], line.data["band"]) == (27, "CRITICAL")
    validated = call(api_client, methods, "post", f"{URL}{fmea_id}/validate/")
    assert validated.status_code == 200, validated.data
    assert validated.data["can_edit_analysis"] is False
    assert validated.data["critical_count"] == 1
    frozen = call(
        api_client, methods, "patch", f"{URL}{fmea_id}/lines/{line.data['id']}/", {"effect": "x"}
    )
    assert frozen.status_code == 400 and frozen.data["code"] == "frozen"
    converted = call(
        api_client,
        methods,
        "post",
        f"{URL}{fmea_id}/lines/{line.data['id']}/create-pm-plan/",
        {"interval_value": 3, "interval_unit": "MONTH"},
    )
    assert converted.status_code == 201, converted.data
    assert converted.data["pm_plan_code"] == "PM-PR-400-A1"
    detail = call(api_client, methods, "get", f"{URL}{fmea_id}/")
    assert detail.data["lines"][0]["pm_plan_code"] == "PM-PR-400-A1"
    assert detail.data["lines"][0]["action_status"] == "DONE"
    listing = call(api_client, methods, "get", f"{URL}?asset={machine.pk}&include_components=true")
    assert [row["id"] for row in listing.data["results"]] == [fmea_id]


def test_team_leader_reads_only(api_client, methods, team_leader_user, machine):
    fmea = fmeas.create(user=methods, title="Presse", asset=machine)
    assert call(api_client, team_leader_user, "get", f"{URL}{fmea.pk}/").status_code == 200
    refused = call(
        api_client, team_leader_user, "post", URL, {"asset": str(machine.pk), "title": "Autre"}
    )
    assert refused.status_code == 403
    line = call(api_client, team_leader_user, "post", f"{URL}{fmea.pk}/lines/", {"function": "x"})
    assert line.status_code == 403


def test_other_site_hidden_generic_visible(
    api_client, methods, make_member, other_machine, motor_type, site
):
    elsewhere = fmeas.create(user=methods, title="Presse 200", asset=other_machine)
    generic = fmeas.create(user=methods, title="Moteurs", asset_class=motor_type)
    local = make_member("planner", site)
    ids = {row["id"] for row in call(api_client, local, "get", URL).data["results"]}
    assert ids == {str(generic.pk)}
    assert call(api_client, local, "get", f"{URL}{elsewhere.pk}/").status_code == 404
    refused = call(api_client, local, "post", f"{URL}{generic.pk}/lines/", {"function": "x"})
    assert refused.status_code == 403


def test_export_is_xlsx(api_client, methods, machine):
    fmea = fmeas.create(user=methods, title="Presse", asset=machine)
    fmeas.save_line(fmea, user=methods, function="Entraîner", severity=1, occurrence=1, detection=1)
    response = call(api_client, methods, "get", f"{URL}{fmea.pk}/export/")
    assert response.status_code == 200
    assert response["Content-Type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml"
    )
    assert response.content[:2] == b"PK"


def test_failure_modes_endpoint(api_client, methods, component):
    fmea = fmeas.create(user=methods, title="Moteur", asset=component)
    fmeas.save_line(
        fmea, user=methods, failure_mode="Grippage", severity=2, occurrence=2, detection=1
    )
    response = call(api_client, methods, "get", f"{URL}failure-modes/?asset={component.pk}")
    assert response.status_code == 200
    assert [row["failure_mode"] for row in response.data] == ["Grippage"]


def test_grid_api(api_client, methods, team_leader_user):
    grid = call(api_client, team_leader_user, "get", "/api/v1/fmea-grid/")
    assert grid.status_code == 200 and grid.data["max_criticality"] == 64
    body = {**grid.data, "critical_threshold": 32}
    assert (
        call(api_client, team_leader_user, "patch", "/api/v1/fmea-grid/", body).status_code == 403
    )
    saved = call(api_client, methods, "patch", "/api/v1/fmea-grid/", body)
    assert saved.status_code == 200, saved.data
    assert saved.data["critical_threshold"] == 32
