from datetime import date
from decimal import Decimal

import pytest

from apps.assets.models import Asset
from apps.assets.services import assets, classes
from apps.core.models import LookupValue, UnitOfMeasure
from apps.core.tests.factories import SiteFactory
from apps.inventory.models import Warehouse
from apps.inventory.services import categories, items, stock, warehouses
from apps.locations import services as locations
from apps.work.models import BaseState

D = Decimal
S = BaseState


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org, code="SFX")


@pytest.fixture
def other_site(org):
    return SiteFactory(organisation=org, code="SOU")


@pytest.fixture
def line(site):
    return locations.create_location(site=site, code="A-E1", name="Ligne E1", location_type="LINE")


@pytest.fixture
def other_line(other_site):
    return locations.create_location(
        site=other_site, code="B-L1", name="Ligne L1", location_type="LINE"
    )


@pytest.fixture
def press(org):
    return classes.create_class(organisation=org, kind="MACHINE_FAMILY", code="PRS", name="Presse")


@pytest.fixture
def motor_type(org):
    return classes.create_class(organisation=org, kind="COMPONENT_TYPE", code="MOT", name="Moteur")


@pytest.fixture
def machine(site, line, press):
    return assets.create_asset(
        site=site,
        node_type="MACHINE",
        location=line,
        asset_class=press,
        code="PR-400",
        name="Presse 400 t",
        downtime_cost_per_hour="850.000",
    )


@pytest.fixture
def component(site, machine, motor_type):
    return assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=motor_type,
        code="PR-400-M1",
        name="Moteur principal",
    )


@pytest.fixture
def other_machine(other_site, other_line, press):
    return assets.create_asset(
        site=other_site,
        node_type="MACHINE",
        location=other_line,
        asset_class=press,
        code="PR-200",
        name="Presse 200 t",
    )


@pytest.fixture
def requester(make_member, site):
    return make_member("requester", site)


@pytest.fixture
def technician_user(make_member, site):
    return make_member("technician", site)


@pytest.fixture
def manager_user(make_member):
    return make_member("maintenance_manager")


@pytest.fixture
def planner_user(make_member):
    return make_member("planner")


# Personnel : une équipe mécanique à Sfax, son chef et un technicien liés à leurs comptes.
@pytest.fixture
def trades(org):
    from apps.people.models import Trade
    from apps.people.services import organisation as organisation_services

    def make(code, name):
        return organisation_services.save_trade(Trade(organisation=org, code=code, name=name))

    return {"MEC": make("MEC", "Mécanique"), "ELE": make("ELE", "Électricité")}


@pytest.fixture
def tech_title(org):
    from apps.people.models import JobTitle
    from apps.people.services import organisation as organisation_services

    return organisation_services.save_job_title(
        JobTitle(organisation=org, code="TECH", name="Technicien", default_category="TECHNICIAN")
    )


@pytest.fixture
def make_employee(site, tech_title, trades):
    from apps.people.services import employees

    def make(number, first_name, last_name, *, user=None, **fields):
        fields.setdefault("site", site)
        fields.setdefault("job_title", tech_title)
        fields.setdefault("trades", [trades["MEC"]])
        employee = employees.create_employee(
            employee_number=number, first_name=first_name, last_name=last_name, **fields
        )
        if user is not None:
            employees.link_user(employee, user)
        return employee

    return make


@pytest.fixture
def team_leader_user(make_member, site):
    return make_member("team_leader", site)


@pytest.fixture
def leader(make_employee, team_leader_user):
    return make_employee("M0003", "Hichem", "Jlassi", user=team_leader_user)


@pytest.fixture
def team(site, trades, leader):
    from apps.people.models import Team
    from apps.people.services import teams

    team = teams.save_team(
        Team(site=site, code="EQ-MEC", name="Mécanique", specialty=trades["MEC"])
    )
    team.leader = leader
    teams.save_team(team)
    leader.team = team
    leader.save()
    return team


@pytest.fixture
def technician(make_employee, technician_user, team):
    return make_employee("M0006", "Amine", "Mansour", user=technician_user, team=team)


@pytest.fixture
def other_technician_user(make_member, site):
    return make_member("technician", site)


@pytest.fixture
def other_technician(make_employee, other_technician_user):
    return make_employee("M0007", "Bilel", "Haddad", user=other_technician_user)


@pytest.fixture
def corrective(org):
    from apps.core.models import LookupValue

    return LookupValue.objects.get(organisation=org, domain="wo_type", code="CORR")


@pytest.fixture
def improvement(org):
    from apps.core.models import LookupValue

    return LookupValue.objects.get(organisation=org, domain="wo_type", code="AMEL")


@pytest.fixture
def make_wo(corrective, machine, manager_user):
    from apps.work.services import orders

    def make(user=None, **fields):
        fields.setdefault("title", "Fuite d'huile vérin")
        fields.setdefault("wo_type", corrective)
        if "location" not in fields:
            fields.setdefault("asset", machine)
        return orders.create_work_order(user=user or manager_user, **fields)

    return make


@pytest.fixture
def move():
    """Fait passer un OT par une suite d'états système (par l'administrateur du test)."""
    from apps.work.models import WorkOrderStatus
    from apps.work.services import workflow

    def go(work_order, user, *states, comment="ok"):
        for state in states:
            target = WorkOrderStatus.objects.get(
                organisation_id=work_order.site.organisation_id, base_state=state
            )
            work_order = workflow.apply_transition(
                work_order, to_status=target, user=user, comment=comment
            )
        return work_order

    return go


@pytest.fixture
def mec_rates(org, trades):
    """Coût standard Mécanique · Technicien : 17,205 en 2025, 18,500 depuis 2026."""
    from datetime import date
    from decimal import Decimal

    from apps.people.services import rates

    for valid_from, cost in ((date(2025, 1, 1), "17.205"), (date(2026, 1, 1), "18.500")):
        rates.add_labor_rate(
            organisation=org,
            trade=trades["MEC"],
            category="TECHNICIAN",
            hourly_cost=Decimal(cost),
            valid_from=valid_from,
        )


# Remplacement de composant (lot 12.1) : pièce de remplacement en stock, OT en cours.
@pytest.fixture
def store(site):
    return warehouses.save_warehouse(
        Warehouse(site=site, code="MAG-SFX", name="Magasin central", is_default=True), user=None
    )


@pytest.fixture
def category(org):
    family = categories.create_category(
        organisation=org, code="ELE", name="Électricité", technical_family="ELECTRICAL"
    )
    return categories.create_category(organisation=org, parent=family, code="MOT", name="Moteurs")


@pytest.fixture
def make_item(org, category):
    def make(name, **fields):
        return items.create_item(
            organisation=org,
            category=category,
            stock_unit=UnitOfMeasure.objects.get(organisation=org, code="pce"),
            name=name,
            reference_cost=D("90.000"),
            **fields,
        )

    return make


@pytest.fixture
def motor(make_item):
    return make_item("Moteur 7,5 kW")


@pytest.fixture
def fitted(component, motor):
    """Le moteur principal de la presse, remplacé par l'article « Moteur 7,5 kW »."""
    Asset.objects.filter(pk=component.pk).update(spare_item=motor, installed_on=date(2024, 3, 1))
    component.refresh_from_db()
    return component


@pytest.fixture
def in_stock(motor, store):
    stock.receive(motor, store, D(3), D("100"), user=None)
    return stock.line_for(motor, store)


@pytest.fixture
def breakage(org):
    return LookupValue.objects.get(organisation=org, domain="removal_reason", code="CASSE")


@pytest.fixture
def wear(org):
    return LookupValue.objects.get(organisation=org, domain="removal_reason", code="USURE")


@pytest.fixture
def running(make_wo, manager_user, move):
    return move(make_wo(), manager_user, S.APPROVED, S.IN_PROGRESS)


# Planning (lot 17) : poste de journée 7 h – 15 h du lundi au vendredi pour l'équipe mécanique.
@pytest.fixture
def day_shifts(site, team):
    from datetime import date, time

    from apps.people.models import CalendarAssignment, ShiftType, WorkCalendar
    from apps.people.services import calendars

    calendars.save_shift_type(
        ShiftType(
            site=site,
            code="J",
            label="Journée",
            start_time=time(7),
            end_time=time(15),
            paid_hours=Decimal(8),
        )
    )
    calendar = calendars.save_calendar(
        WorkCalendar(
            site=site,
            name="Journée",
            regime="CUSTOM",
            cycle_days=7,
            pattern=["J"] * 5 + ["OFF", "OFF"],
        )
    )
    calendars.save_calendar_assignment(
        CalendarAssignment(
            work_calendar=calendar,
            team=team,
            cycle_start=date(2026, 11, 2),
            valid_from=date(2026, 1, 1),
        )
    )
    return calendar
