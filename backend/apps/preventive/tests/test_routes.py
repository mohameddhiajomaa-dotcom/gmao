"""Routes d'inspection (lot 16.2)."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import assets
from apps.preventive.models import InspectionRoute, PMPlan
from apps.preventive.services import generation, plans, routes

pytestmark = pytest.mark.django_db


@pytest.fixture
def second_machine(site, line, press):
    return assets.create_asset(
        site=site,
        node_type="MACHINE",
        location=line,
        asset_class=press,
        code="PR-250",
        name="Presse 250 t",
    )


@pytest.fixture
def route(site, line, machine, second_machine):
    return routes.save_route(
        InspectionRoute(site=site, code="RT-E1", name="Ronde ligne E1", location=line),
        stops=[
            {"asset": second_machine, "instructions": "Écouter le groupe hydraulique"},
            {"asset": machine, "instructions": ""},
        ],
    )


def test_route_keeps_the_stop_order(route, machine, second_machine):
    assert [(s.sequence, s.asset) for s in route.stops.all()] == [
        (1, second_machine),
        (2, machine),
    ]


def test_route_refuses_a_machine_of_another_site(site, line, other_machine):
    with pytest.raises(ValidationError) as error:
        routes.save_route(
            InspectionRoute(site=site, code="RT-X", name="Ronde", location=line),
            stops=[{"asset": other_machine, "instructions": ""}],
        )
    assert "stops" in error.value.message_dict


def test_plan_on_an_empty_route_is_refused(site, line, gamme, prev):
    empty = routes.save_route(
        InspectionRoute(site=site, code="RT-0", name="Vide", location=line), stops=[]
    )
    with pytest.raises(ValidationError) as error:
        plans.save_plan(
            PMPlan(
                site=site, code="PM-RT", name="Ronde", job_plan=gamme, route=empty, wo_type=prev
            ),
            triggers=[
                {
                    "trigger_type": "TIME",
                    "interval_value": 1,
                    "interval_unit": "WEEK",
                    "anchor_date": "2026-01-05",
                }
            ],
        )
    assert "route" in error.value.message_dict


def test_route_order_has_one_task_per_stop_and_gamme_task(route, site, line, gamme, prev, machine):
    plan = plans.save_plan(
        PMPlan(site=site, code="PM-RT", name="Ronde", job_plan=gamme, route=route, wo_type=prev),
        triggers=[
            {
                "trigger_type": "TIME",
                "interval_value": 1,
                "interval_unit": "WEEK",
                "anchor_date": "2026-01-05",
            }
        ],
    )
    from datetime import date

    order = generation.create_order(plan, date(2026, 1, 5))
    assert (order.asset, order.location) == (None, line)
    tasks = list(order.tasks.order_by("sequence"))
    assert len(tasks) == 4
    assert tasks[0].description.startswith("PR-250 · ")
    assert "Écouter le groupe hydraulique" in tasks[0].description
    assert [t.asset.code for t in tasks] == ["PR-250", "PR-250", "PR-400", "PR-400"]
    assert order.parts.get().quantity_planned == Decimal(2)


def test_route_api(api_client, make_member, site, line, machine, second_machine):
    api_client.force_authenticate(make_member("planner"))
    created = api_client.post(
        "/api/v1/inspection-routes/",
        {
            "site": str(site.pk),
            "code": "RT-E1",
            "name": "Ronde ligne E1",
            "location": str(line.pk),
            "stops": [
                {"asset": str(machine.pk), "instructions": "Fuites"},
                {"asset": str(second_machine.pk), "instructions": ""},
            ],
        },
        format="json",
    )
    assert created.status_code == 201, created.json()
    body = created.json()
    assert [s["asset_code"] for s in body["stops"]] == ["PR-400", "PR-250"]
    api_client.force_authenticate(make_member("technician", site))
    assert api_client.get("/api/v1/inspection-routes/").json()["count"] == 1
    refused = api_client.post(
        "/api/v1/inspection-routes/",
        {"site": str(site.pk), "code": "RT-2", "name": "R", "location": str(line.pk), "stops": []},
        format="json",
    )
    assert refused.status_code in (400, 403)


def test_audit_135_decommissioned_machines_are_left_out(
    route, site, line, gamme, prev, machine, second_machine
):
    from datetime import date

    from apps.assets.models import Asset

    Asset.objects.filter(pk=second_machine.pk).update(status="DECOMMISSIONED")
    second_machine.refresh_from_db()
    with pytest.raises(ValidationError):
        routes.save_route(
            InspectionRoute(site=site, code="RT-X", name="Ronde", location=line),
            stops=[{"asset": second_machine, "instructions": ""}],
        )
    plan = plans.save_plan(
        PMPlan(site=site, code="PM-RT", name="Ronde", job_plan=gamme, route=route, wo_type=prev),
        triggers=[
            {
                "trigger_type": "TIME",
                "interval_value": 1,
                "interval_unit": "WEEK",
                "anchor_date": "2026-01-05",
            }
        ],
    )
    order = generation.create_order(plan, date(2026, 1, 5))
    assert {task.asset.code for task in order.tasks.all()} == {"PR-400"}
