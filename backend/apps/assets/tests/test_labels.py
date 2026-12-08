import pytest

from apps.assets.services import assets, labels
from apps.common.models import uuid7
from apps.core.tests.factories import SiteFactory

pytestmark = pytest.mark.django_db
LABELS = "/api/v1/assets/labels/"


def test_the_qr_code_is_an_svg_of_the_sheet_url(api_client, admin, machine, settings):
    settings.FRONTEND_URL = "https://gmao.example"
    assert labels.sheet_url(machine) == f"https://gmao.example/assets/{machine.id}"
    api_client.force_authenticate(admin)
    response = api_client.get(f"/api/v1/assets/{machine.id}/qr-code/")
    assert response["Content-Type"] == "image/svg+xml"
    assert response.content == labels.qr_svg(labels.sheet_url(machine))
    assert b"<svg" in response.content


def test_a_sheet_holds_24_labels(api_client, admin, site, press):
    machines = [
        assets.create_asset(
            site=site,
            node_type="MACHINE",
            asset_class=press,
            code=f"PR-{n:02}",
            name="Presse",
            attributes={"force_t": 100},
        )
        for n in range(25)
    ]
    api_client.force_authenticate(admin)
    response = api_client.post(LABELS, {"assets": [str(m.id) for m in machines]}, format="json")
    assert response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"].startswith('attachment; filename="etiquettes-')
    assert response.content.startswith(b"%PDF")
    # Le PDF compresse ses objets : les pages se comptent sur le document mis en page.
    assert len(labels.render_labels(machines).pages) == 2
    assert len(labels.render_labels(machines[:24]).pages) == 1


def test_labels_refuse_an_invisible_machine(api_client, make_member, org, machine):
    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    body = api_client.post(LABELS, {"assets": [str(machine.id)]}, format="json").json()
    assert body["errors"]["assets"] == ["Machine inconnue."]


def test_labels_are_limited_to_100(api_client, admin):
    api_client.force_authenticate(admin)
    payload = {"assets": [str(uuid7()) for _ in range(101)]}
    body = api_client.post(LABELS, payload, format="json").json()
    assert body["errors"]["assets"] == ["100 étiquettes au plus par planche."]


def test_a_reader_prints_labels(api_client, make_member, machine):
    api_client.force_authenticate(make_member("technician"))
    response = api_client.post(LABELS, {"assets": [str(machine.id)]}, format="json")
    assert response.status_code == 200
