"""Lot 26.4 (E81) : du travail pour essayer l'application terrain avec le technicien de
démonstration (technicien@demo.gmao, Amine Mansour, Sfax).

Trois OT dont il est le chef d'intervention, approuvés et planifiés : aujourd'hui une fuite à
réparer sous consignation sur la presse PR-250 (tâches avec une mesure, un joint à sortir du
magasin), cet après-midi un contrôle des courroies du convoyeur CV-01, dans deux jours un
graissage du centre d'usinage CU-01. Posé à la fin du jeu ; rejouable (repère
dans les réglages de l'organisation)."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset, AssetStatus, NodeType
from apps.core.models import LookupValue, Organisation, Site, UnitOfMeasure, User
from apps.core.services.notifications import suppressed
from apps.inventory.models import Item, ItemStock, StockPolicy, Tracking
from apps.inventory.services.warehouses import default_warehouse
from apps.people.models import Employee
from apps.work.models import (
    BaseState,
    LotoStep,
    WorkOrderPart,
    WorkOrderStatus,
    WorkOrderTransition,
)
from apps.work.services import orders, resources, safety, tasks, workflow

FLAG = "demo_terrain"
TECHNICIAN = "technicien@demo.gmao"
MANAGER = "responsable@demo.gmao"


def seed_terrain(org: Organisation) -> str:
    if (org.settings or {}).get(FLAG):
        return "application terrain : déjà en place"
    technician = User.objects.filter(organisation=org, email=TECHNICIAN).first()
    manager = User.objects.filter(organisation=org, email=MANAGER).first()
    employee = Employee.objects.filter(user=technician).first() if technician else None
    site = Site.objects.filter(organisation=org, code="SFX").first()
    if not (manager and employee and site):
        return "application terrain : comptes de démonstration absents"
    with transaction.atomic(), suppressed():
        created = _seed(org, site, manager, employee)
        org.settings = {**(org.settings or {}), FLAG: True}
        org.save(update_fields=["settings"])
    return f"application terrain : {created} OT du technicien de démonstration"


def _moment(org, day, hour: int, minute: int = 0) -> datetime:
    zone = ZoneInfo(org.timezone or "Africa/Tunis")
    return datetime.combine(day, time(hour, minute), tzinfo=zone)


def _advance(work_order, user, *states):
    """Fait passer l'OT par les états voulus quand le workflow le permet."""
    for state in states:
        transition = (
            WorkOrderTransition.objects.filter(
                from_status=work_order.status,
                to_status__base_state=state,
                to_status__is_active=True,
            )
            .select_related("to_status")
            .order_by("comment_required", "to_status__rank")
            .first()
        )
        target = transition.to_status if transition else None
        if target is None:
            target = WorkOrderStatus.objects.filter(
                organisation_id=work_order.organisation_id, base_state=state, is_active=True
            ).first()
        if target is None:
            continue
        work_order = workflow.apply_transition(
            work_order, to_status=target, user=user, comment="Jeu de démonstration"
        )
    return work_order


def _stocked(site, prefixes) -> Item | None:
    """Premier article stocké, non sérialisé, dont le magasin principal du site a au moins 2."""
    store = default_warehouse(site)
    if store is None:
        return None
    for prefix in prefixes:
        line = (
            ItemStock.objects.filter(
                warehouse=store,
                item__name__startswith=prefix,
                item__stock_policy=StockPolicy.STOCKED,
                item__deleted_at__isnull=True,
                qty_on_hand__gte=Decimal(2),
            )
            .exclude(item__tracking=Tracking.SERIAL)
            .select_related("item")
            .order_by("item__code")
            .first()
        )
        if line is not None and line.qty_available >= 2:
            return line.item
    return None


def _machine(site, preferred: tuple[str, ...], used: set):
    """Machine en service du site : le code exact, sinon le premier qui commence par le préfixe,
    sinon n'importe laquelle (jamais deux fois la même)."""
    rows = Asset.objects.filter(
        site=site, node_type=NodeType.MACHINE, status=AssetStatus.IN_SERVICE
    ).exclude(pk__in=used)
    code, prefix = preferred
    machine = (
        rows.filter(code=code).first()
        or rows.filter(code__startswith=prefix).order_by("code").first()
        or rows.order_by("code").first()
    )
    if machine is not None:
        used.add(machine.pk)
    return machine


def _seed(org, site, manager, employee) -> int:
    today = timezone.localdate()
    corrective = LookupValue.objects.get(organisation=org, domain="wo_type", code="CORR")
    preventive = LookupValue.objects.filter(organisation=org, domain="wo_type", code="PREV").first()
    used: set = set()
    machines = [
        _machine(site, preferred, used)
        for preferred in (("PR-250", "PR-"), ("CV-01", "CV-"), ("CU-01", "CU-"))
    ]
    if None in machines:
        return 0
    bar = UnitOfMeasure.objects.filter(organisation=org, code="bar").first()
    plans = [
        {
            "title": "Fuite d'huile sur le vérin principal",
            "wo_type": corrective,
            "asset": machines[0],
            "priority": 1,
            "planned": (_moment(org, today, 9), _moment(org, today, 11)),
            "loto": True,
            "tasks": [
                ("Vérifier l'absence de fuite après remontage", "CHECK", None, None),
                ("Mesurer la pression hydraulique", "MEASURE", Decimal(116), Decimal(124)),
            ],
            "parts": [(("Joint",), Decimal(2))],
        },
        {
            "title": "Contrôle des courroies du convoyeur",
            "wo_type": preventive or corrective,
            "asset": machines[1],
            "priority": 2,
            "planned": (_moment(org, today, 14), _moment(org, today, 15, 30)),
            "loto": False,
            "tasks": [
                ("Contrôler la tension des courroies", "CHECK", None, None),
                ("Noter l'usure constatée", "TEXT", None, None),
            ],
            "parts": [],
        },
        {
            "title": "Graissage des paliers",
            "wo_type": preventive or corrective,
            "asset": machines[2],
            "priority": 3,
            "planned": (
                _moment(org, today + timedelta(days=2), 8),
                _moment(org, today + timedelta(days=2), 9),
            ),
            "loto": False,
            "tasks": [("Graisser les paliers avant et arrière", "CHECK", None, None)],
            "parts": [(("Graisse", "Huile"), Decimal(1))],
        },
    ]
    for plan in plans:
        start, end = plan["planned"]
        work_order = orders.create_work_order(
            user=manager,
            title=plan["title"],
            wo_type=plan["wo_type"],
            asset=plan["asset"],
            priority=plan["priority"],
            lead_employee=employee,
            planned_start=start,
            planned_end=end,
            due_date=end + timedelta(hours=6),
            requires_loto=plan["loto"],
        )
        for description, kind, low, high in plan["tasks"]:
            tasks.add_task(
                work_order,
                user=manager,
                description=description,
                result_type=kind,
                unit=bar if kind == "MEASURE" else None,
                expected_min=low,
                expected_max=high,
            )
        # La fiche sécurité de la machine (bloc 3.1) a pu poser ses étapes : pas de doublon.
        if work_order.requires_loto and not work_order.loto_steps.exists():
            for phase in ("LOCK", "UNLOCK"):
                safety.save_loto_step(
                    LotoStep(
                        work_order=work_order,
                        phase=phase,
                        isolation_point="Sectionneur principal Q1",
                        energy_type="ELECTRICAL",
                        instruction="Cadenas personnel et étiquette." if phase == "LOCK" else "",
                    ),
                    user=manager,
                )
        for prefixes, quantity in plan["parts"]:
            item = _stocked(site, prefixes)
            if item is not None:
                resources.save_part(
                    WorkOrderPart(work_order=work_order, item=item, quantity_planned=quantity),
                    user=manager,
                )
        _advance(work_order, manager, BaseState.APPROVED, BaseState.PLANNED)
    return len(plans)
