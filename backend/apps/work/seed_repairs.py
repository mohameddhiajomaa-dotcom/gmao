"""Lot 20.2 (E75) : réparations de rotables de démonstration, après le jeu des unités (20.1).

- en cours, externe, en retard : l'unité déposée par le remplacement sur CP-11 (Sousse), chez
  « Électro-Maintenance du Sahel », BC envoyé ;
- en cours, interne (Sfax) : un moteur neuf trouvé défectueux au contrôle avant pose ;
- close, interne, réparée (Sfax) : l'autre moteur neuf, roulement remplacé à l'atelier ;
- close, externe, réparée : un ancien variateur 37 kW déposé, revenu de chez le réparateur ;
- close, mise au rebut : une ancienne pompe à engrenages, carter fissuré.
Les OT internes clos le sont directement (jeu), avec un coût réel. Rejouable : rien n'est refait
s'il existe déjà une réparation."""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset, AssetStatus, NodeType
from apps.assets.services.assets import root_machine
from apps.core.models import Company, Organisation, User
from apps.inventory.models import Item, SerialCondition, SerialState, SerialUnit, Warehouse
from apps.inventory.services import serials
from apps.work.models import BaseState, ComponentRepair, WorkOrder, WorkOrderStatus
from apps.work.services import repairs

D = Decimal


def _close_work_order(work_order, cost: str) -> None:
    status = WorkOrderStatus.objects.filter(
        organisation_id=work_order.organisation_id, base_state=BaseState.CLOSED, is_active=True
    ).first()
    WorkOrder.objects.filter(pk=work_order.pk).update(
        status=status,
        base_state=BaseState.CLOSED,
        total_cost=D(cost),
        labor_cost=D(cost),
        actual_start=timezone.now() - timedelta(days=3),
        actual_end=timezone.now() - timedelta(days=1),
    )


def _old_unit(org, code: str, number: str, user):
    """Ancienne unité déposée (n° connu), sur le site du premier composant de l'article."""
    item = Item.objects.filter(organisation=org, code=code).first()
    if item is None:
        return None
    component = (
        Asset.objects.filter(spare_item=item, node_type=NodeType.COMPONENT)
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .order_by("code")
        .first()
    )
    if component is None or SerialUnit.objects.filter(item=item, serial_number=number).exists():
        return None
    machine = root_machine(component)
    return serials.create_unit(
        item,
        number,
        state=SerialState.REMOVED,
        event_type="DECLARED",
        user=user,
        condition=SerialCondition.USED,
        machine=machine,
        component=component,
        cumulative_usage=D("21500"),
        usage_since_repair=D("9800"),
        comment="Unité déposée avant la reprise (jeu de démonstration)",
    )


def seed_repairs(org: Organisation) -> str:
    if ComponentRepair.objects.filter(organisation=org).exists():
        return "réparations : déjà présentes"
    with transaction.atomic():
        return _seed(org)


def _seed(org: Organisation) -> str:
    from apps.purchasing.services import orders

    manager = User.objects.filter(organisation=org, email="responsable@demo.gmao").first()
    storekeeper = User.objects.filter(organisation=org, email="magasinier@demo.gmao").first()
    buyer = User.objects.filter(organisation=org, email="acheteur@demo.gmao").first()
    electric = Company.objects.filter(organisation=org, name="Électro-Maintenance du Sahel").first()
    sfx = Warehouse.objects.filter(site__organisation=org, code="MAG-SFX").first()
    today = timezone.localdate()
    done = []

    # 1. Externe en cours, en retard : l'unité déposée par le remplacement du jeu 20.1.
    removed = (
        SerialUnit.objects.filter(item__organisation=org, state=SerialState.REMOVED)
        .order_by("serial_number")
        .first()
    )
    if removed is not None and electric is not None:
        repair = repairs.send(
            removed,
            user=storekeeper or manager,
            repair_type="EXTERNAL",
            repairer=electric,
            unit_price=D("1450"),
            expected_return_on=today - timedelta(days=5),
            failure_description="Défaut surintensité répété, ventilateur bloqué.",
        )
        orders.send(repair.purchase_order_line.purchase_order, user=buyer, notify_supplier=False)
        done.append(repair.code)

    # 2 et 3. Deux moteurs neufs du magasin de Sfax : l'un en réparation interne, l'autre réparé.
    motors = list(
        SerialUnit.objects.filter(
            item__organisation=org, item__code="ELE-MOT-00008", state=SerialState.IN_STOCK
        ).order_by("serial_number")
    )
    if len(motors) >= 2 and sfx is not None:
        fixed = repairs.send(
            motors[0],
            user=storekeeper or manager,
            repair_type="INTERNAL",
            warehouse=sfx,
            expected_return_on=today - timedelta(days=2),
            failure_description="Roulement côté accouplement bruyant au contrôle avant pose.",
        )
        _close_work_order(fixed.work_order, "185.400")
        repairs.close(
            fixed, user=manager, result="REPAIRED", diagnosis="Roulement 6309 remplacé, essais OK."
        )
        pending = repairs.send(
            motors[1],
            user=storekeeper or manager,
            repair_type="INTERNAL",
            warehouse=sfx,
            expected_return_on=today + timedelta(days=7),
            failure_description="Défaut d'isolement mesuré avant pose (12 MΩ).",
        )
        done += [fixed.code, pending.code]

    # 4. Ancien variateur 37 kW : réparé à l'extérieur, revenu.
    drive = _old_unit(org, "ELN-VAR-00007", "VF37-18-0907", manager)
    if drive is not None and electric is not None:
        repair = repairs.send(
            drive,
            user=manager,
            repair_type="EXTERNAL",
            repairer=electric,
            unit_price=D("2100"),
            expected_return_on=today - timedelta(days=1),
            failure_description="Carte de puissance HS (IGBT).",
        )
        orders.send(repair.purchase_order_line.purchase_order, user=buyer, notify_supplier=False)
        repairs.close(repair, user=manager, result="REPAIRED")
        done.append(repair.code)

    # 5. Ancienne pompe à engrenages : diagnostic interne, mise au rebut.
    pump = _old_unit(org, "HYD-POM-00002", "PE16-17-0412", manager)
    if pump is not None:
        repair = repairs.send(
            pump,
            user=manager,
            repair_type="INTERNAL",
            failure_description="Débit insuffisant, échauffement.",
        )
        _close_work_order(repair.work_order, "96.000")
        repairs.close(
            repair, user=manager, result="SCRAPPED", diagnosis="Carter fissuré : irréparable."
        )
        done.append(repair.code)
    return f"réparations : {len(done)} ({', '.join(done)})"
