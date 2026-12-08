"""Lot 29.1 (E85) : API des prédictions, recalcul, modèles, tâche de nuit, droits."""

from decimal import Decimal

import pytest

from apps.monitoring.models import MlModel
from apps.monitoring.services import predictive
from apps.monitoring.tasks import run_predictions
from apps.monitoring.tests.test_predictive import drift, fill

pytestmark = pytest.mark.django_db


@pytest.fixture
def drifting(make_point):
    point = make_point()
    fill(point, [2.4] * 120 + drift(), noise=0.25, seed=2)
    return point


def url(asset, suffix=""):
    return f"/api/v1/assets/{asset.pk}/predictions/{suffix}"


def test_asset_predictions_endpoint(api_client, machine, manager_user, drifting):
    predictive.run_machines([machine])
    api_client.force_authenticate(manager_user)
    response = api_client.get(url(machine))
    assert response.status_code == 200
    body = response.json()
    assert body["computed_at"] is not None
    assert body["summary"]["points"] == 1
    assert body["summary"]["anomalous_points"] == 1
    [row] = body["points"]
    assert row["point"]["code"] == "VIB-1"
    assert row["point"]["alarm_high"] == "7.1000"
    assert row["anomaly"]["status"] == "ANOMALY"
    assert len(row["series"]) == 60
    assert row["series"][-1]["is_anomaly"] is True
    assert row["rul"]["status"] in ("ESTIMATED", "REACHED")


def test_predictions_not_computed_yet(api_client, machine, manager_user, make_point):
    make_point()
    api_client.force_authenticate(manager_user)
    body = api_client.get(url(machine)).json()
    assert body["computed_at"] is None
    [row] = body["points"]
    assert row["anomaly"]["status"] == "NOT_COMPUTED"
    assert row["rul"] == {
        "status": "NOT_COMPUTED",
        "day": None,
        "days": None,
        "low": None,
        "high": None,
        "threshold": None,
        "model": None,
        "r2": None,
    }


def test_predictions_of_a_component_are_its_machine(
    api_client, machine, component, manager_user, drifting
):
    predictive.run_machines([machine])
    api_client.force_authenticate(manager_user)
    body = api_client.get(url(component)).json()
    assert [row["point"]["asset_code"] for row in body["points"]] == [machine.code]


def test_requester_has_no_predictions(api_client, machine, requester, drifting):
    api_client.force_authenticate(requester)
    assert api_client.get(url(machine)).status_code == 404
    assert api_client.post(url(machine, "refresh/")).status_code == 404


def test_refresh_needs_change_right_and_recomputes(
    api_client, machine, technician_user, manager_user, drifting
):
    api_client.force_authenticate(technician_user)
    assert api_client.get(url(machine)).status_code == 200
    assert api_client.post(url(machine, "refresh/")).status_code == 403
    api_client.force_authenticate(manager_user)
    response = api_client.post(url(machine, "refresh/"))
    assert response.status_code == 200
    assert response.json()["summary"]["anomalous_points"] == 1
    assert MlModel.objects.filter(point=drifting).count() == 2


def test_ml_models_list_filters(
    api_client, machine, other_machine, manager_user, make_point, drifting
):
    other = make_point("TEMP-9", asset=other_machine, alarm_high=Decimal("100"))
    fill(other, [50.0] * 40, noise=1)
    predictive.run_machines([machine, other_machine])
    api_client.force_authenticate(manager_user)
    rows = api_client.get("/api/v1/ml/models/", {"asset": machine.pk}).json()["results"]
    assert sorted(row["model_type"] for row in rows) == ["ISOLATION_FOREST", "RUL"]
    assert {row["point_code"] for row in rows} == {"VIB-1"}
    forest = next(row for row in rows if row["model_type"] == "ISOLATION_FOREST")
    assert forest["version"] == 1
    assert forest["artifact_path"] == ""
    assert forest["metrics"]["status"] == "ANOMALY"
    by_site = api_client.get("/api/v1/ml/models/", {"site": other_machine.site_id}).json()
    assert {row["point_code"] for row in by_site["results"]} == {"TEMP-9"}


def test_run_predictions_task_counts_points(machine, drifting):
    assert run_predictions() == 1
    assert MlModel.objects.filter(point=drifting).count() == 2
