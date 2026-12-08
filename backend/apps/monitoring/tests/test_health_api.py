"""Lot 28.1 (E83) : instantanés, santé d'une machine, matrice Santé × Criticité, droits."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.assets.models import Asset
from apps.monitoring.models import AssetHealthSnapshot, Measurement, MeasurementPoint
from apps.monitoring.services import health
from apps.monitoring.tasks import snapshot_health

pytestmark = pytest.mark.django_db


def alarm(point):
    moment = timezone.now() - timedelta(hours=1)
    MeasurementPoint.objects.filter(pk=point.pk).update(
        last_status="ALARM", last_measured_at=moment
    )
    Measurement.objects.create(point=point, value=9, measured_at=moment, status="ALARM")


def test_snapshot_once_per_day(machine, other_machine):
    health.snapshot([machine])
    health.snapshot([machine])
    assert AssetHealthSnapshot.objects.filter(asset=machine).count() == 1
    assert snapshot_health() >= 2
    assert AssetHealthSnapshot.objects.filter(asset=machine).count() == 1


def test_asset_health_endpoint_with_history(api_client, machine, manager_user, make_point):
    alarm(make_point())
    today = timezone.localdate()
    for days, score in ((60, 90), (30, 75)):
        AssetHealthSnapshot.objects.create(
            asset=machine,
            day=today - timedelta(days=days),
            score=score,
            components={},
            method_version="1",
        )
    api_client.force_authenticate(manager_user)
    body = api_client.get(f"/api/v1/assets/{machine.pk}/health/").json()
    assert body["components"]["measurements"]["alarm"] == ["VIB-1"]
    assert body["band"] == health.band(body["score"])
    assert set(body["weights"]) == {"measurements", "failures", "backlog"}
    assert [row["score"] for row in body["history"]] == [90, 75]


def test_matrix_counts_cells_and_lists_machines(
    api_client, machine, manager_user, make_point, site, line, press
):
    from apps.assets.services import assets

    Asset.objects.filter(pk=machine.pk).update(criticality="A")
    alarm(make_point())
    assets.create_asset(
        site=site,
        node_type="MACHINE",
        location=line,
        asset_class=press,
        code="PR-100",
        name="Presse 100 t",
    )
    api_client.force_authenticate(manager_user)
    body = api_client.get(f"/api/v1/health/matrix/?site={site.pk}").json()
    assert len(body["cells"]) == 9
    assert sum(cell["count"] for cell in body["cells"]) == 2
    row = next(row for row in body["machines"] if row["code"] == "PR-400")
    expected = health.compute(Asset.objects.get(pk=machine.pk))
    assert (row["criticality"], row["score"], row["band"]) == ("A", expected.score, expected.band)
    cell = next(
        cell for cell in body["cells"] if cell["criticality"] == "A" and cell["band"] == row["band"]
    )
    assert cell["count"] == 1 and cell["priority"] is True


def test_requester_has_no_health(api_client, machine, requester):
    api_client.force_authenticate(requester)
    assert api_client.get(f"/api/v1/assets/{machine.pk}/health/").status_code == 404
    assert api_client.get("/api/v1/health/matrix/").status_code == 403
