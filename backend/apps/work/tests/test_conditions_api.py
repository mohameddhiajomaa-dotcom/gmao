"""API du filtre sur mesure (bloc 6.3, E62) : `where` des listes, schéma, options, suggestions."""

import json
from decimal import Decimal

import pytest

from apps.core.models import SavedView
from apps.core.tests.factories import OrganisationFactory, SiteFactory
from apps.people.models import Team
from apps.work.models import WorkOrderAssignment
from apps.work.services import labor

pytestmark = pytest.mark.django_db


def where(*rules, op="and"):
    return json.dumps({"op": op, "rules": list(rules)})


def test_schema_lists_fields_and_operators(api_client, manager_user):
    api_client.force_authenticate(manager_user)
    body = api_client.get("/api/v1/filters/work_orders/schema/").json()
    fields = {row["key"]: row for row in body["fields"]}
    assert fields["team"]["operators"] == ["in", "not_in", "empty", "not_empty"]
    assert fields["team"]["has_options"] is True
    assert fields["asset"]["type"] == "tree"
    assert {"value": "1", "label": "P1"} in fields["priority"]["choices"]
    assert api_client.get("/api/v1/filters/unknown/schema/").status_code == 404


def test_schema_requires_list_permission(api_client, make_member, site):
    api_client.force_authenticate(make_member("requester", site))
    assert api_client.get("/api/v1/filters/employees/schema/").status_code == 403


def test_list_where_filters_and_counts_distinct(
    api_client, manager_user, make_wo, trades, technician, other_technician
):
    order = make_wo(title="Deux intervenants")
    make_wo(title="Sans intervenant")
    for person in (technician, other_technician):
        labor.save_assignment(
            WorkOrderAssignment(
                work_order=order, trade=trades["MEC"], employee=person, planned_hours=Decimal(1)
            ),
            user=manager_user,
        )
    api_client.force_authenticate(manager_user)
    rule = {
        "field": "employee",
        "operator": "in",
        "value": [str(technician.pk), str(other_technician.pk)],
    }
    body = api_client.get("/api/v1/work-orders/", {"where": where(rule)}).json()
    assert body["count"] == 1
    assert [row["title"] for row in body["results"]] == ["Deux intervenants"]


def test_list_bad_where_is_400(api_client, manager_user):
    api_client.force_authenticate(manager_user)
    broken = api_client.get("/api/v1/work-orders/", {"where": "{pas du json"})
    assert broken.status_code == 400
    assert "where" in json.dumps(broken.json())
    unknown = api_client.get(
        "/api/v1/work-orders/", {"where": where({"field": "x", "operator": "in", "value": []})}
    )
    assert unknown.status_code == 400


def test_export_follows_where(api_client, manager_user, make_wo):
    make_wo(title="Fuite vérin")
    make_wo(title="Graissage")
    api_client.force_authenticate(manager_user)
    rule = {"field": "title", "operator": "contains", "value": "vérin"}
    response = api_client.get(
        "/api/v1/work-orders/export/", {"file_format": "csv", "where": where(rule)}
    )
    content = response.content.decode("utf-8-sig")
    assert "Fuite vérin" in content
    assert "Graissage" not in content


def test_other_lists_accept_where(api_client, manager_user, machine, component):
    api_client.force_authenticate(manager_user)
    rule = {"field": "node_type", "operator": "in", "value": ["COMPONENT"]}
    body = api_client.get("/api/v1/assets/", {"where": where(rule)}).json()
    assert [row["code"] for row in body["results"]] == [component.code]
    for path, field, value in (
        ("/api/v1/work-requests/", "urgency", ["URGENT"]),
        ("/api/v1/items/", "criticality", ["VITAL"]),
        ("/api/v1/employees/", "status", ["ACTIVE"]),
    ):
        rule = {"field": field, "operator": "in", "value": value}
        assert api_client.get(path, {"where": where(rule)}).status_code == 200, path


def test_options_scoped_to_organisation(api_client, manager_user, site, team):
    other = SiteFactory(organisation=OrganisationFactory(), code="ZZZ")
    Team.objects.create(site=other, code="X", name="Équipe étrangère")
    api_client.force_authenticate(manager_user)
    rows = api_client.get("/api/v1/filters/work_orders/options/team/").json()
    assert [row["label"] for row in rows] == ["EQ-MEC — Mécanique"]
    found = api_client.get("/api/v1/filters/work_orders/options/team/", {"search": "méca"}).json()
    assert len(found) == 1
    assert api_client.get("/api/v1/filters/work_orders/options/nope/").status_code == 404


def test_options_ids_resolve_labels(api_client, manager_user, team):
    api_client.force_authenticate(manager_user)
    rows = api_client.get("/api/v1/filters/work_orders/options/team/", {"ids": str(team.pk)}).json()
    assert rows == [{"id": str(team.pk), "label": "EQ-MEC — Mécanique"}]
    bad = api_client.get("/api/v1/filters/work_orders/options/team/", {"ids": "nope"})
    assert bad.status_code == 400


def test_suggest_machine_by_code(api_client, manager_user, machine):
    api_client.force_authenticate(manager_user)
    rows = api_client.get("/api/v1/filters/work_orders/suggest/", {"q": "PR-4"}).json()
    assert {"field": "asset", "value": str(machine.pk)}.items() <= rows[0].items()
    assert rows[0]["label"] == "PR-400 — Presse 400 t"
    assert api_client.get("/api/v1/filters/work_orders/suggest/", {"q": "P"}).json() == []


def test_saved_view_pinned_and_planning_resource(api_client, manager_user):
    api_client.force_authenticate(manager_user)
    created = api_client.post(
        "/api/v1/saved-views/",
        {
            "resource": "planning",
            "name": "Presses critiques en retard",
            "filters": {"where": {"op": "and", "rules": []}},
            "is_pinned": True,
        },
        format="json",
    )
    assert created.status_code == 201, created.json()
    assert created.json()["is_pinned"] is True
    assert SavedView.objects.get().is_pinned
    rows = api_client.get("/api/v1/saved-views/", {"resource": "planning"}).json()
    names = [row["name"] for row in (rows["results"] if "results" in rows else rows)]
    assert names == ["Presses critiques en retard"]
