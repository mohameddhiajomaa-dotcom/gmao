"""Lot 23.2 (E78) : API des incidents et presque-accidents."""

import pytest

pytestmark = pytest.mark.django_db
URL = "/api/v1/safety-incidents/"


def call(api_client, user, method, path, body=None):
    api_client.force_authenticate(user)
    return getattr(api_client, method)(path, body, format="json")


def test_technician_declares_hse_analyses_and_closes(
    api_client, make_wo, technician_user, technician, make_member, site
):
    work_order = make_wo()
    declared = call(
        api_client,
        technician_user,
        "post",
        URL,
        {
            "work_order": str(work_order.pk),
            "incident_type": "NEAR_MISS",
            "severity": "HIGH",
            "occurred_at": "2026-11-20T09:30:00+01:00",
            "description": "Flexible hydraulique éclaté à côté de l'opérateur.",
            "immediate_actions": "Zone balisée, pression coupée.",
            "involved": [str(technician.pk)],
        },
    )
    assert declared.status_code == 201, declared.data
    incident_id = declared.data["id"]
    assert declared.data["work_order_code"] == work_order.code
    assert declared.data["involved_names"] == ["Amine Mansour"]
    refused = call(
        api_client,
        technician_user,
        "post",
        f"{URL}{incident_id}/analyse/",
        {"causes": "x", "corrective_actions": "y"},
    )
    assert refused.status_code == 403
    hse = make_member("hse", site)
    analysed = call(
        api_client,
        hse,
        "post",
        f"{URL}{incident_id}/analyse/",
        {"causes": "Flexible hors d'âge", "corrective_actions": "Remplacer tous les 5 ans"},
    )
    assert analysed.status_code == 200, analysed.data
    closed = call(api_client, hse, "post", f"{URL}{incident_id}/close/")
    assert closed.data["status"] == "CLOSED"
    mine = call(api_client, hse, "get", f"{URL}?employee={technician.pk}")
    assert [row["id"] for row in mine.data["results"]] == [incident_id]
    on_order = call(api_client, technician_user, "get", f"{URL}?work_order={work_order.pk}")
    assert len(on_order.data["results"]) == 1


def test_other_site_hidden(api_client, make_member, other_site, site, admin):
    from django.utils import timezone

    from apps.work.services import incidents

    incidents.declare(
        user=admin,
        site=other_site,
        incident_type="INCIDENT",
        severity="LOW",
        occurred_at=timezone.now(),
        description="Coupure légère sans arrêt.",
    )
    local_hse = make_member("hse", site)
    assert call(api_client, local_hse, "get", URL).data["results"] == []
