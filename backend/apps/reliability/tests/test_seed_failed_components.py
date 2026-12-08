"""Lot 22.2 (E77) : le jeu renseigne le composant défaillant des pannes de l'historique."""

import pytest

from apps.assets.services import assets, classes
from apps.core.models import LookupValue
from apps.reliability.seed_failed_components import seed_failed_components
from apps.work.models import FailureCode, WorkOrder, WorkOrderStatus

pytestmark = pytest.mark.django_db


def _failure(org, asset, problem_code):
    problem = FailureCode.objects.get(organisation=org, code=problem_code)
    return WorkOrder.objects.create(
        organisation=org,
        site=asset.site,
        code=f"OT-{problem_code}-{asset.code}",
        title="Panne",
        wo_type=LookupValue.objects.get(organisation=org, domain="wo_type", code="CORR"),
        asset=asset,
        status=WorkOrderStatus.objects.filter(organisation=org, base_state="CLOSED").first(),
        base_state="CLOSED",
        failure_class=problem.parent,
        failure_problem=problem,
    )


def test_failed_component_follows_the_failure_mode(org, site, machine, component):
    reducer_type = classes.create_class(
        organisation=org, kind="COMPONENT_TYPE", code="RED", name="Réducteur"
    )
    reducer = assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=reducer_type,
        code="PR-400-R1",
        name="Réducteur",
    )
    motor_failure = _failure(org, machine, "ELE-MOT")
    reducer_failure = _failure(org, machine, "MEC-FUI")
    on_component = _failure(org, component, "MEC-VIB")
    unknown = _failure(org, machine, "UTI-AIR")
    summary = seed_failed_components(org)
    assert summary == "composants défaillants : 4 pannes renseignées"
    for work_order, expected in (
        (motor_failure, component),
        (reducer_failure, reducer),
        (on_component, component),
    ):
        work_order.refresh_from_db()
        assert work_order.failed_component == expected
    unknown.refresh_from_db()
    assert unknown.failed_component in (component, reducer)
    assert seed_failed_components(org) == "composants défaillants : 0 pannes renseignées"
