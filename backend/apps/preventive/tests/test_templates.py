"""Plans préventifs des modèles de machine (lot 16.2)."""

from decimal import Decimal

import pytest
from django.utils import timezone

from apps.assets.services import templates as template_services
from apps.common.exceptions import BusinessRuleError
from apps.preventive.models import JobPlan, PMPlan
from apps.preventive.services import job_plans
from apps.preventive.services import templates as pm_templates
from apps.preventive.services.schedule import shift

pytestmark = pytest.mark.django_db


@pytest.fixture
def template(org, press):
    return template_services.create_template(
        organisation=org, asset_class=press, code="MDL-PRS", name="Presse type"
    )


def add_rows(template, gamme):
    pm_templates.add_template_plan(
        template, job_plan=gamme, trigger_type="TIME", interval_value=3, interval_unit="MONTH"
    )
    pm_templates.add_template_plan(
        template, job_plan=gamme, trigger_type="METER", meter_interval=Decimal(500)
    )


def test_template_plans_change_only_in_draft(template, gamme):
    add_rows(template, gamme)
    assert template.pm_plans.count() == 2
    template_services.activate(template)
    with pytest.raises(BusinessRuleError):
        pm_templates.add_template_plan(
            template, job_plan=gamme, trigger_type="TIME", interval_value=1, interval_unit="YEAR"
        )
    with pytest.raises(BusinessRuleError):
        pm_templates.delete_template_plan(template.pm_plans.first())


def test_new_version_copies_the_plans(template, gamme):
    add_rows(template, gamme)
    template_services.activate(template)
    draft = template_services.new_version(template)
    assert draft.pm_plans.count() == 2


def test_new_machine_gets_the_template_plans(template, gamme, site, line):
    add_rows(template, gamme)
    template_services.activate(template)
    machine = template_services.instantiate(template, site=site, code="PR-900", location=line)
    plans = list(PMPlan.objects.filter(asset=machine).order_by("code"))
    assert [plan.code for plan in plans] == ["PM-PR-900-T1", "PM-PR-900-T2"]
    assert plans[0].next_due_date == shift(timezone.localdate(), 3, "MONTH")
    trigger = plans[1].triggers.get()
    assert (trigger.meter.asset, trigger.meter.meter_type) == (machine, "RUNNING_HOURS")
    assert trigger.meter_interval == Decimal(500)


def test_a_draft_gamme_is_skipped(template, org, site, line):
    draft = job_plans.save_job_plan(
        JobPlan(organisation=org, code="GM-BRO", name="Brouillon"), tasks=[], parts=[], skills=[]
    )
    pm_templates.add_template_plan(
        template, job_plan=draft, trigger_type="TIME", interval_value=1, interval_unit="MONTH"
    )
    template_services.activate(template)
    machine = template_services.instantiate(template, site=site, code="PR-901", location=line)
    assert not PMPlan.objects.filter(asset=machine).exists()


def test_template_plan_api(api_client, make_member, template, gamme):
    api_client.force_authenticate(make_member("planner"))
    url = f"/api/v1/machine-templates/{template.pk}/pm-plans/"
    created = api_client.post(
        url,
        {
            "job_plan": str(gamme.pk),
            "trigger_type": "TIME",
            "interval_value": 6,
            "interval_unit": "MONTH",
        },
        format="json",
    )
    assert created.status_code == 201, created.json()
    rows = api_client.get(url).json()
    assert [(row["job_plan_code"], row["interval_value"]) for row in rows] == [("GM-PRS", 6)]
