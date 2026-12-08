"""Lot 26.4 (E81) : widgets de la phase 3 « Incidents à traiter » et « Actions AMDEC »."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.analytics.widgets import REGISTRY, ROLE_DEFAULTS
from apps.reliability.models import ActionStatus
from apps.reliability.services import fmeas
from apps.work.services import incidents

pytestmark = pytest.mark.django_db


def widget(api_client, user, code):
    api_client.force_authenticate(user)
    response = api_client.get(f"/api/v1/dashboard/widgets/{code}/")
    assert response.status_code == 200, response.content
    return response.json()


def declare(user, site, severity, description, *, days=1, incident_type="INCIDENT"):
    return incidents.declare(
        user=user,
        incident_type=incident_type,
        severity=severity,
        occurred_at=timezone.now() - timedelta(days=days),
        description=description,
        site=site,
    )


def test_open_incidents_most_severe_first_and_site_scoped(
    api_client, make_member, site, other_site, technician_user, manager_user
):
    low = declare(technician_user, site, "LOW", "Flaque d'huile près de la presse", days=1)
    high = declare(technician_user, site, "HIGH", "Chute d'une pièce du pont", days=3)
    closed = declare(technician_user, site, "MEDIUM", "Carter mal fixé", days=2)
    incidents.analyse(closed, user=manager_user, causes="Vis manquante", corrective_actions="Fixé")
    incidents.close(closed, user=manager_user)
    declare(manager_user, other_site, "HIGH", "Ailleurs", days=1)
    body = widget(api_client, make_member("hse", site), "open_incidents")
    assert [row["code"] for row in body["items"]] == [high.code, low.code]
    assert body["items"][0]["kind"] == "incident"
    values = {value["key"]: value["value"] for value in body["values"]}
    assert values == {"open": 2, "analysed": 0, "high": 1}


def test_fmea_actions_overdue_first_with_owner(
    api_client, make_member, site, machine, methods, technician
):
    fmea = fmeas.create(user=methods, title="Presse", asset=machine)
    today = timezone.localdate()
    base = {
        "failure_mode": "Échauffement",
        "severity": 3,
        "occurrence": 3,
        "detection": 2,
    }
    later = fmeas.save_line(
        fmea,
        user=methods,
        recommended_action="Ajouter une sonde",
        action_due_on=today + timedelta(days=20),
        **base,
    )
    late = fmeas.save_line(
        fmea,
        user=methods,
        recommended_action="Nettoyer la ventilation",
        action_owner=technician,
        action_due_on=today - timedelta(days=5),
        **base,
    )
    fmeas.save_line(
        fmea,
        user=methods,
        recommended_action="Déjà fait",
        action_status=ActionStatus.DONE,
        **base,
    )
    fmeas.save_line(fmea, user=methods, recommended_action="", **base)
    body = widget(api_client, methods, "fmea_actions")
    assert [row["title"] for row in body["items"]] == [
        late.recommended_action,
        later.recommended_action,
    ]
    assert body["items"][0]["overdue"] is True
    assert body["items"][0]["id"] == str(fmea.pk)
    assert "Amine Mansour" in body["items"][0]["detail"]
    values = {value["key"]: value["value"] for value in body["values"]}
    assert values == {"overdue": 1, "todo": 2, "unassigned": 1}


def test_without_the_right_the_widgets_are_absent(api_client, make_member, site):
    requester = make_member("requester", site)
    api_client.force_authenticate(requester)
    for code in ("open_incidents", "fmea_actions"):
        assert api_client.get(f"/api/v1/dashboard/widgets/{code}/").status_code in (403, 404)


def test_role_defaults_include_the_phase_3_widgets():
    assert "open_incidents" in ROLE_DEFAULTS["hse"]
    assert "open_incidents" in ROLE_DEFAULTS["maintenance_manager"]
    assert "open_incidents" in ROLE_DEFAULTS["management"]
    assert "fmea_actions" in ROLE_DEFAULTS["maintenance_manager"]
    assert "fmea_actions" in ROLE_DEFAULTS["planner"]
    assert {"open_incidents", "fmea_actions"} <= set(REGISTRY)
