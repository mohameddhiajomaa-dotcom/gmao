"""API de l'application terrain (lot 26.1, E81) : instantané, synchronisation, photos, purge."""

import uuid
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.core.models import Document
from apps.work.models import BaseState, SyncOperation
from apps.work.services import mobile_sync, tasks

pytestmark = pytest.mark.django_db
S = BaseState
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa75\x81\x84"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
SYNC = "/api/v1/mobile/sync/"
BOOTSTRAP = "/api/v1/mobile/bootstrap/"
PHOTOS = "/api/v1/mobile/photos/"


@pytest.fixture
def started(make_wo, manager_user, move, technician):
    return move(make_wo(lead_employee=technician), manager_user, S.APPROVED, S.IN_PROGRESS)


@pytest.fixture
def client(api_client, technician_user):
    api_client.force_authenticate(technician_user)
    return api_client


def operation(kind, **payload):
    return {
        "key": str(uuid.uuid4()),
        "kind": kind,
        "at": timezone.now().isoformat(),
        "payload": payload,
    }


def photo(name="avant.png"):
    return SimpleUploadedFile(name, PNG, content_type="image/png")


def test_sync_endpoint_returns_one_result_per_operation(client, started, manager_user):
    task = tasks.add_task(started, user=manager_user, description="Contrôler")
    body = {
        "operations": [
            operation("timer.start", work_order=str(started.pk)),
            operation(
                "task.result",
                work_order=str(started.pk),
                task=str(task.pk),
                result="OK",
                original={"result": "", "measured_value": None, "comment": ""},
            ),
            operation("timer.start", work_order=str(uuid.uuid4())),
        ]
    }
    response = client.post(SYNC, body, format="json")
    assert response.status_code == 200
    results = response.json()["results"]
    assert [row["status"] for row in results] == ["APPLIED", "APPLIED", "REJECTED"]
    assert results[0]["key"] == body["operations"][0]["key"]
    assert results[2]["code"] == "not_found"


def test_sync_refuses_more_than_fifty(client, started):
    body = {"operations": [operation("timer.stop", work_order=str(started.pk))] * 51}
    assert client.post(SYNC, body, format="json").status_code == 400


def test_sync_refuses_an_unknown_kind(client):
    body = {"operations": [operation("asset.delete", work_order=str(uuid.uuid4()))]}
    assert client.post(SYNC, body, format="json").status_code == 400


def test_bootstrap_endpoint_requires_login(api_client, client, started):
    assert api_client.__class__().get(BOOTSTRAP).status_code == 401
    response = client.get(BOOTSTRAP)
    assert response.status_code == 200
    body = response.json()
    assert [row["code"] for row in body["work_orders"]] == [started.code]
    assert body["profile"]["full_name"]


def test_photo_upload_is_idempotent_and_typed_before_after(client, started):
    key = str(uuid.uuid4())
    data = {"key": key, "target": "work_order", "target_id": str(started.pk), "phase": "BEFORE"}
    first = client.post(PHOTOS, {**data, "file": photo()}, format="multipart")
    assert first.status_code == 201
    assert first.json()["status"] == "APPLIED"
    again = client.post(PHOTOS, {**data, "file": photo()}, format="multipart")
    assert again.status_code == 200
    assert again.json()["document"] == first.json()["document"]
    [document] = Document.objects.filter(object_id=started.pk)
    assert document.kind == "PHOTO_BEFORE"
    assert started.code in document.title


def test_photo_of_a_request_created_offline(client, technician_user, machine):
    pk = uuid.uuid4()
    [created] = mobile_sync.apply_batch(
        technician_user,
        [
            {
                "key": uuid.uuid4(),
                "kind": "request.create",
                "at": timezone.now(),
                "payload": {"id": str(pk), "asset": str(machine.pk), "title": "Bruit anormal"},
            }
        ],
    )
    assert created["status"] == "APPLIED"
    response = client.post(
        PHOTOS,
        {"key": str(uuid.uuid4()), "target": "work_request", "target_id": str(pk), "file": photo()},
        format="multipart",
    )
    assert response.status_code == 201
    assert Document.objects.get(object_id=pk).kind == "PHOTO"


def test_photo_of_an_unknown_work_order_is_refused_once(client):
    data = {
        "key": str(uuid.uuid4()),
        "target": "work_order",
        "target_id": str(uuid.uuid4()),
        "phase": "AFTER",
    }
    response = client.post(PHOTOS, {**data, "file": photo()}, format="multipart")
    assert response.status_code == 400
    assert response.json()["status"] == "REJECTED"
    assert SyncOperation.objects.filter(kind="photo.upload").count() == 1


def test_purge_removes_operations_older_than_30_days(started, technician_user):
    mobile_sync.apply_batch(
        technician_user,
        [{"key": uuid.uuid4(), "kind": "timer.start", "at": timezone.now(), "payload": {}}],
    )
    old = SyncOperation.objects.create(
        user=technician_user, key=uuid.uuid4(), kind="timer.stop", status="APPLIED"
    )
    SyncOperation.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=31))
    from apps.work.tasks import purge_sync_operations

    assert purge_sync_operations() == 1
    assert SyncOperation.objects.count() == 1
