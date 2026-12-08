import itertools
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from apps.assets.services import assets, classes
from apps.core.models import LookupValue
from apps.core.tests.factories import SiteFactory
from apps.locations import services as locations
from apps.work.models import FailureCode, WorkOrder, WorkOrderStatus, WorkRequest

TZ = ZoneInfo("Africa/Tunis")
_codes = itertools.count(1)


def at(year, month, day, hour=0, minute=0) -> datetime:
    """Instant à l'heure du site."""
    return datetime(year, month, day, hour, minute, tzinfo=TZ)


JANUARY = (at(2026, 1, 1), at(2026, 1, 31))  # 30 jours


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org, code="SFX")


@pytest.fixture
def other_site(org):
    return SiteFactory(organisation=org, code="SOU")


@pytest.fixture
def line(site):
    return locations.create_location(site=site, code="L1", name="Ligne 1", location_type="LINE")


@pytest.fixture
def line2(site):
    return locations.create_location(site=site, code="L2", name="Ligne 2", location_type="LINE")


@pytest.fixture
def family(org):
    return classes.create_class(organisation=org, kind="MACHINE_FAMILY", code="PRS", name="Presse")


@pytest.fixture
def component_type(org):
    return classes.create_class(organisation=org, kind="COMPONENT_TYPE", code="MOT", name="Moteur")


@pytest.fixture
def make_machine(site, line, family):
    def make(code, *, site=site, location=line, **fields):
        fields.setdefault("annual_operating_hours", 3650)
        fields.setdefault("commissioning_date", date(2020, 1, 1))
        return assets.create_asset(
            site=site,
            node_type="MACHINE",
            location=location,
            asset_class=family,
            code=code,
            name=f"Machine {code}",
            **fields,
        )

    return make


@pytest.fixture
def machine(make_machine):
    return make_machine("M1", downtime_cost_per_hour="100.000", replacement_value="3000.000")


@pytest.fixture
def component(site, machine, component_type):
    return assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=component_type,
        code="M1-C1",
        name="Moteur",
    )


@pytest.fixture
def make_work_order(org):
    """OT créé directement en base : les indicateurs ne font que les lire."""
    failure_class = FailureCode.objects.filter(organisation=org, level="CLASS").first()

    def make(
        asset=None,
        *,
        location=None,
        category="CORRECTIVE",
        state="CLOSED",
        downtime=None,
        coded=True,
        costs=None,
        started=None,
        ended=None,
        created=None,
    ):
        target = asset or location
        wo_type = LookupValue.objects.filter(
            organisation=org, domain="wo_type", system_category=category
        ).first()
        status = WorkOrderStatus.objects.filter(organisation=org, base_state=state).first()
        costs = costs or {}
        labor = Decimal(costs.get("labor", "0"))
        parts = Decimal(costs.get("parts", "0"))
        services = Decimal(costs.get("services", "0"))
        loss = costs.get("loss")
        if started is None and state in {"IN_PROGRESS", "COMPLETED", "CLOSED"}:
            started = downtime[0] if downtime else at(2026, 1, 10, 8)
        if ended is None and state in {"COMPLETED", "CLOSED"} and started is not None:
            ended = started + timedelta(hours=1)
        work_order = WorkOrder.objects.create(
            organisation=org,
            site=target.site,
            code=f"OT-T-{next(_codes)}",
            title="Essai",
            wo_type=wo_type,
            asset=asset,
            location=location,
            status=status,
            base_state=state,
            actual_start=started,
            actual_end=ended,
            production_stopped=downtime is not None,
            downtime_start=downtime[0] if downtime else None,
            downtime_end=downtime[1] if downtime else None,
            failure_class=failure_class if coded and category == "CORRECTIVE" else None,
            labor_cost=labor,
            parts_cost=parts,
            service_cost=services,
            total_cost=labor + parts + services,
            production_loss=None if loss is None else Decimal(loss),
        )
        if created is not None:
            WorkOrder.objects.filter(pk=work_order.pk).update(created_at=created)
            work_order.refresh_from_db()
        return work_order

    return make


@pytest.fixture
def make_request(org, admin):
    def make(asset, requested_at, triaged_at=None):
        return WorkRequest.objects.create(
            organisation=org,
            site=asset.site,
            code=f"DI-T-{next(_codes)}",
            asset=asset,
            title="Essai",
            requested_by=admin,
            requested_at=requested_at,
            triaged_at=triaged_at,
        )

    return make


@pytest.fixture
def make_employee(org, site):
    """Fiche du personnel, liée à un compte si `user` est donné."""
    from apps.people.models import JobTitle
    from apps.people.services import employees
    from apps.people.services import organisation as organisation_services

    title = organisation_services.save_job_title(
        JobTitle(organisation=org, code="TECH", name="Technicien", default_category="TECHNICIAN")
    )

    def make(number, first_name, last_name, *, user=None, **fields):
        fields.setdefault("site", site)
        fields.setdefault("job_title", title)
        employee = employees.create_employee(
            employee_number=number, first_name=first_name, last_name=last_name, **fields
        )
        if user is not None:
            employees.link_user(employee, user)
        return employee

    return make


@pytest.fixture
def make_team(site):
    """Équipe du site dirigée par `leader`."""
    from apps.people.models import Team
    from apps.people.services import teams

    def make(code, leader):
        team = teams.save_team(Team(site=site, code=code, name=f"Équipe {code}"))
        team.leader = leader
        teams.save_team(team)
        leader.team = team
        leader.save()
        return team

    return make
