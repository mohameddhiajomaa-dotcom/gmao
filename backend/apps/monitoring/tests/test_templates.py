"""Lot 27.2 (E82, E14) : points de mesure des modèles de machine."""

from decimal import Decimal

import pytest

from apps.assets.services import templates as template_services
from apps.common.exceptions import BusinessRuleError
from apps.monitoring.models import MeasurementPoint
from apps.monitoring.services import templates as point_templates

pytestmark = pytest.mark.django_db


@pytest.fixture
def template(org, press):
    return template_services.create_template(
        organisation=org, asset_class=press, code="MDL-PRS", name="Presse type"
    )


def add_point(template, vibration, mm_s, code="VIB-1"):
    return point_templates.add_template_point(
        template,
        code=code,
        name="Vibration palier",
        measure_type=vibration,
        unit=mm_s,
        warning_high=Decimal("4.5"),
        alarm_high=Decimal("7.1"),
        alarm_action="ALERT_AND_WR",
    )


def test_template_points_change_only_in_draft_and_are_validated(template, vibration, mm_s):
    add_point(template, vibration, mm_s)
    with pytest.raises(Exception) as error:
        point_templates.add_template_point(
            template,
            code="T1",
            name="Température",
            measure_type=vibration,
            warning_high=Decimal(9),
            alarm_high=Decimal(8),
        )
    assert "alarm_high" in error.value.message_dict
    template_services.activate(template)
    with pytest.raises(BusinessRuleError):
        add_point(template, vibration, mm_s, code="VIB-2")


def test_template_points_copied_on_instantiation(template, vibration, mm_s, site, line):
    add_point(template, vibration, mm_s)
    template_services.activate(template)
    machine = template_services.instantiate(template, site=site, code="PR-900", location=line)
    [point] = MeasurementPoint.objects.filter(asset=machine)
    assert (point.code, point.warning_high, point.alarm_high, point.alarm_action, point.site) == (
        "VIB-1",
        Decimal("4.5"),
        Decimal("7.1"),
        "ALERT_AND_WR",
        site,
    )


def test_template_points_copied_to_new_version(template, vibration, mm_s):
    add_point(template, vibration, mm_s)
    template_services.activate(template)
    draft = template_services.new_version(template)
    assert [row.code for row in draft.measurement_points.all()] == ["VIB-1"]


def test_template_points_endpoint(api_client, admin, template, vibration, mm_s):
    api_client.force_authenticate(admin)
    url = f"/api/v1/machine-templates/{template.pk}/measurement-points/"
    created = api_client.post(
        url,
        {
            "code": "vib-1",
            "name": "Vibration",
            "measure_type": str(vibration.pk),
            "alarm_high": "7",
        },
        format="json",
    )
    assert created.status_code == 201, created.content
    assert [row["code"] for row in api_client.get(url).json()] == ["VIB-1"]
