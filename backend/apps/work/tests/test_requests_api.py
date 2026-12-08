from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.work.models import WorkRequest
from apps.work.services import requests

pytestmark = pytest.mark.django_db

URL = "/api/v1/work-requests/"
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa75\x81\x84"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def make(user, asset, **fields):
    fields.setdefault("title", "Fuite d'huile")
    return requests.create_request(user=user, asset=asset, **fields)


def test_the_requester_creates_and_sees_only_his_requests(
    api_client, requester, make_member, site, machine
):
    colleague = make_member("requester", site)
    theirs = make(colleague, machine)
    api_client.force_authenticate(requester)
    response = api_client.post(
        URL,
        {
            "asset": str(machine.id),
            "title": "Bruit anormal",
            "urgency": "URGENT",
            "production_stopped": True,
            "source": "QR",
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["source"], body["status"], body["asset_code"]) == ("QR", "SUBMITTED", "PR-400")
    assert body["can_cancel"] is True
    listed = api_client.get(URL).json()
    assert [row["code"] for row in listed["results"]] == [body["code"]]
    assert api_client.get(f"{URL}{theirs.id}/").status_code == 404


def test_the_technician_sees_every_request_of_his_site(
    api_client, requester, technician_user, machine, other_machine, make_member, other_site
):
    make(requester, machine)
    make(make_member("requester", other_site), other_machine)
    api_client.force_authenticate(technician_user)
    assert api_client.get(URL).json()["count"] == 1


def test_only_triagers_reject(api_client, requester, technician_user, manager_user, machine):
    wr = make(requester, machine)
    api_client.force_authenticate(technician_user)
    assert api_client.post(f"{URL}{wr.id}/reject/", {"reason": "x"}).status_code == 403
    api_client.force_authenticate(manager_user)
    response = api_client.post(f"{URL}{wr.id}/reject/", {"reason": "Hors périmètre"})
    assert response.status_code == 200, response.json()
    assert response.json()["status"] == "REJECTED"


def test_the_triage_list_puts_urgent_requests_first_then_the_oldest(
    api_client, requester, manager_user, machine
):
    normal_old = make(requester, machine, title="Ancienne")
    urgent = make(requester, machine, title="Urgente", urgency="URGENT")
    normal_new = make(requester, machine, title="Récente")
    now = timezone.now()
    WorkRequest.objects.filter(pk=normal_old.pk).update(requested_at=now - timedelta(days=3))
    WorkRequest.objects.filter(pk=urgent.pk).update(requested_at=now - timedelta(hours=1))
    api_client.force_authenticate(manager_user)
    rows = api_client.get(URL, {"open": "true"}).json()["results"]
    assert [row["title"] for row in rows] == [
        urgent.title,
        normal_old.title,
        normal_new.title,
    ]


def test_mine_filters_the_current_user(api_client, requester, manager_user, machine):
    make(requester, machine)
    make(manager_user, machine)
    api_client.force_authenticate(manager_user)
    assert api_client.get(URL, {"mine": "true"}).json()["count"] == 1


def test_the_requester_cancels_his_request_but_not_another(
    api_client, requester, make_member, site, machine
):
    mine = make(requester, machine)
    theirs = make(make_member("requester", site), machine)
    api_client.force_authenticate(requester)
    assert api_client.post(f"{URL}{mine.id}/cancel/").json()["status"] == "CANCELLED"
    assert api_client.post(f"{URL}{theirs.id}/cancel/").status_code == 404


def test_a_technician_cannot_cancel_a_colleague_request(
    api_client, requester, technician_user, machine
):
    wr = make(requester, machine)
    api_client.force_authenticate(technician_user)
    assert api_client.post(f"{URL}{wr.id}/cancel/").status_code == 403


def test_the_requester_attaches_a_photo_to_his_request_only(
    api_client, requester, make_member, site, machine
):
    mine = make(requester, machine)
    theirs = make(make_member("requester", site), machine)
    api_client.force_authenticate(requester)

    def upload(wr):
        photo = SimpleUploadedFile("fuite.png", PNG, content_type="image/png")
        return api_client.post(
            "/api/v1/documents/",
            {
                "target": f"work.workrequest:{wr.id}",
                "kind": "PHOTO",
                "title": "Photo de la fuite",
                "file": photo,
            },
            format="multipart",
        )

    assert upload(mine).status_code == 201
    assert upload(theirs).status_code == 404
    listed = api_client.get("/api/v1/documents/", {"target": f"work.workrequest:{mine.id}"})
    assert listed.json()["count"] == 1


def test_similar_requests_endpoint(api_client, requester, manager_user, machine, component):
    wr = make(requester, machine)
    make(requester, component, title="Moteur bruyant")
    api_client.force_authenticate(manager_user)
    rows = api_client.get(f"{URL}{wr.id}/similar/").json()
    assert [row["title"] for row in rows] == ["Moteur bruyant"]


def test_a_request_filtered_by_machine_includes_its_components(
    api_client, requester, manager_user, machine, component
):
    make(requester, component, title="Moteur bruyant")
    api_client.force_authenticate(manager_user)
    assert api_client.get(URL, {"asset": str(machine.id)}).json()["count"] == 1


def test_editing_a_request_keeps_its_target_on_its_site(
    api_client, requester, manager_user, machine, other_machine
):
    wr = make(requester, machine)
    api_client.force_authenticate(manager_user)
    moved = api_client.patch(f"{URL}{wr.id}/", {"asset": str(other_machine.id)}, format="json")
    assert moved.status_code == 400
    assert "asset" in moved.json()["errors"]
    emptied = api_client.patch(f"{URL}{wr.id}/", {"asset": None}, format="json")
    assert emptied.status_code == 400
    renamed = api_client.patch(f"{URL}{wr.id}/", {"title": "Fuite au vérin"}, format="json")
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Fuite au vérin"
