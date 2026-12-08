"""Jeu de démonstration du suivi des commandes, des réceptions et des non-conformités (lot 10.1).

Historique sur 18 mois : derrière chaque recomplètement trimestriel du stock reconstitué au lot 8
(mouvements « Réapprovisionnement »), un BC reçu chez le fournisseur principal de l'article (un
quart chez celui de rang 2), avec accusé de réception, date promise, parfois un report, des
relances pour les retards et une réception liée au mouvement existant (le stock ne change pas).
Chaque fournisseur a un profil fixe de ponctualité et de conformité ; un refus devient une
non-conformité clôturée en avoir et le BC est clôturé.

En cours : les BC envoyés du lot 9 sont confirmés, l'un reçu en partie avec deux non-conformités,
l'autre (en EUR) en douane ; la DA issue d'un OT est commandée, en retard, et son OT passe en
attente de pièces ; le BC brouillon de Sousse est envoyé sans accusé de réception. Aucun e-mail."""

import random
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Company, CompanyStatus, Organisation, User
from apps.core.models.numbering import NumberingSequence, ObjectType
from apps.core.services.notifications import suppressed
from apps.core.services.numbering import format_code, next_code
from apps.inventory.models import MovementType, StockMovement
from apps.purchasing.models import (
    FollowUpChannel,
    FollowUpEvent,
    NonConformity,
    OrderFollowUp,
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderStatus,
    PurchaseRequest,
    PurchaseRequestStatus,
    Receipt,
    ReceiptLine,
    RequestOrigin,
    Shipment,
    SupplierItem,
)
from apps.purchasing.services import nonconformities, orders, receipts, shipments, tracking

D = Decimal
S = PurchaseOrderStatus
REPLENISHMENT = "Réapprovisionnement"
VAT = D("19")
RESCHEDULE_REASONS = (
    "Rupture chez le fabricant",
    "Retard de transport",
    "Contrôle qualité supplémentaire chez le fournisseur",
    "Fermeture d'usine du fournisseur",
)
NC_TEXTS = {
    "QUALITY": "Traces d'oxydation sur une partie du lot.",
    "DAMAGED": "Emballages écrasés, pièces déformées.",
    "QUANTITY": "Quantité livrée supérieure au bon de livraison.",
}


def _at(day: date, hour: int = 10) -> datetime:
    return timezone.make_aware(datetime.combine(day, time(hour)))


def _summary(org) -> str:
    done = PurchaseOrder.objects.filter(organisation=org, status__in=[S.RECEIVED, S.CLOSED])
    receipt_count = Receipt.objects.filter(purchase_order__organisation=org).count()
    nc_count = NonConformity.objects.filter(organisation=org).count()
    shipment_count = Shipment.objects.filter(purchase_order__organisation=org).count()
    return (
        f"{done.count()} BC reçus ou clôturés, {receipt_count} réceptions, "
        f"{nc_count} non-conformités, {shipment_count} expéditions"
    )


def _profile(supplier) -> tuple[float, float]:
    """Ponctualité et conformité propres au fournisseur (stables d'un passage à l'autre)."""
    rng = random.Random(f"profil-{supplier.code}")  # noqa: S311 (jeu de démonstration)
    return rng.uniform(0.55, 0.92), rng.uniform(0.82, 1.0)


class _Codes:
    """Codes des années passées par le motif de numérotation (compteur du jeu) ; année en cours
    par la numérotation normale."""

    def __init__(self, org: Organisation):
        self.org = org
        self.year = timezone.localdate().year
        self.counters: dict = defaultdict(int)
        self.patterns = {
            row.object_type: row.pattern
            for row in NumberingSequence.objects.filter(
                organisation=org, site__isnull=True, scope_key=""
            )
        }

    def next(self, object_type: str, site, day: date) -> str:
        if day.year == self.year:
            return next_code(self.org.pk, object_type, site=site, at=day)
        self.counters[(object_type, day.year)] += 1
        return format_code(
            self.patterns[object_type],
            value=self.counters[(object_type, day.year)],
            at=day,
            site_code=site.code,
        )


MAX_LINES = 3
DIRECT_PARTS = (
    "Kit de joints spécial sur mesure",
    "Flexible hydraulique sur mesure",
    "Pièce usinée sur plan",
    "Courroie crantée longueur spéciale",
    "Capteur de remplacement (modèle obsolète)",
    "Accouplement élastique sur mesure",
    "Carte électronique réparée",
    "Galet de guidage usiné",
)


def _history(org, users, codes: _Codes, rng: random.Random) -> None:
    conditions: dict = defaultdict(list)
    for row in (
        SupplierItem.objects.filter(item__organisation=org, is_active=True)
        .exclude(supplier__status=CompanyStatus.BLOCKED)
        .select_related("supplier")
        .order_by("preference_rank", "created_at")
    ):
        conditions[row.item_id].append(row)
    # 1. Recomplètements du stock reconstitué : la réception est liée au mouvement existant.
    movements = (
        StockMovement.objects.filter(
            item_stock__warehouse__site__organisation=org,
            movement_type=MovementType.RECEIPT,
            comment=REPLENISHMENT,
            receipt_line__isnull=True,
        )
        .select_related("item_stock__item", "item_stock__warehouse__site", "lot")
        .order_by("performed_at", "created_at")
    )
    groups: dict = defaultdict(list)
    for movement in movements:
        options = conditions.get(movement.item_stock.item_id, [])
        if not options:
            continue
        chosen = options[1] if len(options) > 1 and rng.random() < 0.25 else options[0]
        warehouse = movement.item_stock.warehouse
        groups[(movement.performed_at, chosen.supplier.code, warehouse.code)].append(
            {
                "supplier": chosen.supplier,
                "site": warehouse.site,
                "item": movement.item_stock.item,
                "supplier_item": chosen,
                "description": movement.item_stock.item.name,
                "accepted": movement.quantity,
                "cost": movement.unit_cost,
                "movement": movement,
                "warehouse": warehouse,
                "work_order": None,
            }
        )
    for (moment, _supplier, _warehouse), specs in sorted(groups.items()):
        for index in range(0, len(specs), MAX_LINES):
            _historic_order(org, specs[index : index + MAX_LINES], moment, users, codes, rng)
    # 2. Achats directs de pièces hors catalogue pour les OT clôturés de l'historique.
    _direct_purchases(org, users, codes, rng, conditions)


def _direct_purchases(org, users, codes: _Codes, rng, conditions) -> None:
    """Une pièce hors catalogue achetée pour chaque OT clôturé de l'historique : ligne de BC
    destinée à l'OT, pièce d'OT saisie (son coût entre dans l'OT), aucune entrée en stock."""
    from apps.work.models import BaseState, WorkOrder

    suppliers = sorted(
        {row.supplier for rows in conditions.values() for row in rows},
        key=lambda company: company.code,
    )
    if not suppliers:
        return
    since = timezone.now() - timedelta(days=540)
    work_orders = (
        WorkOrder.objects.filter(
            organisation=org,
            base_state=BaseState.CLOSED,
            actual_start__gte=since,
        )
        .select_related("site")
        .order_by("actual_start", "code")
    )
    for work_order in work_orders:
        supplier = rng.choice(suppliers)
        cost = D(str(round(rng.uniform(45, 900), 1))).quantize(D("0.001"))
        received_at = work_order.actual_start - timedelta(days=1)
        spec = {
            "supplier": supplier,
            "site": work_order.site,
            "item": None,
            "supplier_item": None,
            "description": rng.choice(DIRECT_PARTS),
            "accepted": D(rng.randint(1, 4)),
            "cost": cost,
            "movement": None,
            "warehouse": None,
            "work_order": work_order,
        }
        _historic_order(org, [spec], received_at, users, codes, rng)


def _historic_order(org, specs, received_at, users, codes: _Codes, rng) -> None:
    from apps.work.models import WorkOrderPart
    from apps.work.services import costs

    buyer, storekeeper = users["acheteur"], users["magasinier"]
    supplier, site = specs[0]["supplier"], specs[0]["site"]
    received_day = timezone.localdate(received_at)
    on_time_rate, conformity_rate = _profile(supplier)
    foreign = supplier.currency != org.currency
    rate = (
        (D("3.30") + D(str(round(rng.uniform(0, 0.12), 4)))).quantize(D("0.000001"))
        if foreign
        else D(1)
    )
    announced = [
        spec["supplier_item"].lead_time_days for spec in specs if spec["supplier_item"] is not None
    ]
    lead = max(announced, default=0) or supplier.total_lead_time_days or 7
    on_time = rng.random() < on_time_rate
    initial = (
        received_day + timedelta(days=rng.randint(0, 3))
        if on_time
        else received_day - timedelta(days=rng.randint(2, 12))
    )
    rescheduled = not on_time and rng.random() < 0.6
    promised = received_day + timedelta(days=1) if rescheduled else initial
    ordered_on = initial - timedelta(days=lead)
    sent_at = _at(ordered_on, 9)
    confirmed_at = _at(min(ordered_on + timedelta(days=rng.randint(1, 3)), received_day), 15)
    order = PurchaseOrder.objects.create(
        organisation=org,
        site=site,
        code=codes.next(ObjectType.PO, site, ordered_on),
        supplier=supplier,
        buyer=buyer,
        supplier_contact=orders._primary_contact(supplier),
        status=S.RECEIVED,
        ordered_on=ordered_on,
        sent_at=sent_at,
        supplier_order_ref=f"AR-{rng.randint(10000, 99999)}",
        confirmed_at=confirmed_at,
        currency=supplier.currency,
        exchange_rate=rate,
        payment_terms="30 jours fin de mois",
        created_by=buyer,
        updated_by=buyer,
    )
    receipt = Receipt.objects.create(
        purchase_order=order,
        code=codes.next(ObjectType.RCPT, site, received_day),
        received_at=received_at,
        received_by=storekeeper,
        delivery_note_ref=f"BL-{rng.randint(1000, 9999)}",
        created_by=storekeeper,
        updated_by=storekeeper,
    )
    lines = []
    refusals = []
    for spec in specs:
        accepted = spec["accepted"]
        refused = D(0)
        if rng.random() > conformity_rate:
            refused = max(D(1), (accepted * D(str(rng.uniform(0.1, 0.3)))).quantize(D("1")))
        cost = spec["cost"]
        price = (cost / rate).quantize(D("0.0001"), rounding=ROUND_HALF_UP) if foreign else cost
        line = PurchaseOrderLine.objects.create(
            purchase_order=order,
            item=spec["item"],
            supplier_item=spec["supplier_item"],
            description=spec["description"],
            quantity_ordered=accepted + refused,
            quantity_received=accepted,
            unit_price=price,
            vat_rate=VAT,
            warehouse=spec["warehouse"],
            work_order=spec["work_order"],
            initial_promised_on=initial,
            promised_on=promised,
            expected_on=promised,
            reschedule_count=1 if rescheduled else 0,
            created_by=buyer,
            updated_by=buyer,
        )
        movement = spec["movement"]
        receipt_line = ReceiptLine.objects.create(
            receipt=receipt,
            purchase_order_line=line,
            quantity_received=accepted + refused,
            quantity_accepted=accepted,
            quantity_rejected=refused,
            unit_cost=cost,
            lot_number=movement.lot.number if movement is not None and movement.lot_id else "",
            expires_on=movement.lot.expires_on
            if movement is not None and movement.lot_id
            else None,
            stock_movement=movement,
            created_by=storekeeper,
            updated_by=storekeeper,
        )
        work_order = spec["work_order"]
        if work_order is not None:
            unit_cost = cost.quantize(D("0.001"))
            WorkOrderPart.objects.create(
                work_order=work_order,
                description=spec["description"],
                quantity_planned=accepted,
                quantity_used=accepted,
                unit_cost=unit_cost,
                cost=(accepted * unit_cost).quantize(D("0.001")),
                created_by=buyer,
                updated_by=buyer,
            )
            costs.refresh(work_order)
        lines.append(line)
        if refused:
            refusals.append(receipt_line)
    if refusals:
        order.status = S.CLOSED
        order.save(update_fields=["status"])
    orders.refresh_totals(order)
    for line in lines:
        line.purchase_order = order
        tracking.refresh_line(line)
    _historic_journal(order, lines[0], buyer, storekeeper, receipt, initial, promised, on_time, rng)
    for receipt_line in refusals:
        _historic_nonconformity(org, receipt_line, receipt, buyer, codes, rng)
    PurchaseOrder.objects.filter(pk=order.pk).update(created_at=sent_at)
    Receipt.objects.filter(pk=receipt.pk).update(created_at=receipt.received_at)


def _historic_journal(order, line, buyer, storekeeper, receipt, initial, promised, on_time, rng):
    log = tracking.log
    log(order, FollowUpEvent.SENT, user=buyer, channel=FollowUpChannel.EMAIL, at=order.sent_at)
    log(
        order,
        FollowUpEvent.CONFIRMED,
        user=buyer,
        comment=f"Accusé de réception {order.supplier_order_ref}",
        at=order.confirmed_at,
    )
    if not on_time:
        log(
            order,
            FollowUpEvent.REMINDER,
            line=line,
            automatic=True,
            channel=FollowUpChannel.EMAIL,
            at=_at(initial, 8),
        )
    if promised != initial:
        log(
            order,
            FollowUpEvent.DATE_CHANGED,
            user=buyer,
            line=line,
            old_date=initial,
            new_date=promised,
            comment=rng.choice(RESCHEDULE_REASONS),
            at=_at(initial, 11),
        )
    log(
        order,
        FollowUpEvent.DELIVERED,
        user=storekeeper,
        comment=receipt.code,
        at=receipt.received_at,
    )


def _historic_nonconformity(org, receipt_line, receipt, buyer, codes: _Codes, rng) -> None:
    order = receipt.purchase_order
    received = receipt.received_at
    nc_type = rng.choice(tuple(NC_TEXTS))
    nc = NonConformity.objects.create(
        organisation=org,
        site=order.site,
        code=codes.next(ObjectType.NC, order.site, timezone.localdate(received)),
        receipt_line=receipt_line,
        purchase_order=order,
        supplier=order.supplier,
        item=receipt_line.purchase_order_line.item,
        nc_type=nc_type,
        quantity=receipt_line.quantity_rejected,
        description=NC_TEXTS[nc_type],
        status="CLOSED",
        claimed_at=received + timedelta(days=1),
        returned_at=received + timedelta(days=4),
        return_ref=f"RET-{rng.randint(100, 999)}",
        resolution="CREDIT_NOTE",
        resolution_comment=f"Avoir A-{rng.randint(1000, 9999)}",
        closed_at=received + timedelta(days=12),
        closed_by=buyer,
        created_by=buyer,
        updated_by=buyer,
    )
    NonConformity.objects.filter(pk=nc.pk).update(created_at=received)


def _sent_on(order: PurchaseOrder, day: date) -> PurchaseOrder:
    """Date l'envoi dans le passé (et son événement du journal)."""
    moment = _at(day, 9)
    PurchaseOrder.objects.filter(pk=order.pk).update(sent_at=moment, ordered_on=day)
    OrderFollowUp.objects.filter(purchase_order=order, event_type=FollowUpEvent.SENT).update(
        occurred_at=moment
    )
    order.refresh_from_db()
    return order


def _confirm(order, buyer, promises: dict, confirmed_day: date) -> PurchaseOrder:
    lines = list(order.lines.order_by("created_at"))
    tracking.confirm(
        order,
        user=buyer,
        supplier_order_ref=f"AR-{order.code[-5:]}",
        lines=[(line, promises.get(index, promises[0])) for index, line in enumerate(lines)],
    )
    moment = _at(confirmed_day, 15)
    PurchaseOrder.objects.filter(pk=order.pk).update(confirmed_at=moment)
    OrderFollowUp.objects.filter(purchase_order=order, event_type=FollowUpEvent.CONFIRMED).update(
        occurred_at=moment
    )
    order.refresh_from_db()
    return order


def _current(org, users) -> None:
    buyer, storekeeper = users["acheteur"], users["magasinier"]
    today = timezone.localdate()
    now = timezone.now()
    sent = {
        order.supplier.name: order
        for order in PurchaseOrder.objects.filter(organisation=org, status=S.SENT).select_related(
            "supplier"
        )
    }
    # BC en TND reçu en partie : une non-conformité ouverte, une réclamée.
    skf = sent.get("SKF Tunisie")
    if skf is not None:
        skf = _sent_on(skf, today - timedelta(days=12))
        skf = _confirm(
            skf,
            buyer,
            {0: today - timedelta(days=3), 1: today + timedelta(days=6)},
            today - timedelta(days=10),
        )
        first, second = skf.lines.order_by("created_at")[:2]
        receipts.receive(
            skf,
            user=storekeeper,
            lines=[
                _row(first, first.quantity_ordered, first.quantity_ordered - 3, "QUALITY",
                     "Bagues marquées : traces de chocs sur 3 roulements."),
                _row(second, second.quantity_ordered, second.quantity_ordered - 2, "DAMAGED",
                     "Deux cartons écrasés pendant le transport."),
            ],
            delivery_note_ref="BL-SKF-77812",
            received_at=now - timedelta(days=2),
        )  # fmt: skip
        claimed = NonConformity.objects.filter(purchase_order=skf, nc_type="DAMAGED").first()
        if claimed is not None:
            nonconformities.claim(claimed, user=buyer, notify_supplier=False)
    # BC en EUR : expédition maritime arrivée, en douane.
    bosch = sent.get("Bosch Rexroth")
    if bosch is not None:
        bosch = _sent_on(bosch, today - timedelta(days=20))
        bosch = _confirm(bosch, buyer, {0: today + timedelta(days=4)}, today - timedelta(days=18))
        shipment = shipments.announce(
            bosch,
            user=buyer,
            lines=[(line, line.remaining) for line in bosch.lines.all()],
            supplier_shipment_ref="BR-EXP-55104",
            shipped_on=today - timedelta(days=10),
            transport_mode="SEA",
            carrier_name="CMA CGM",
            tracking_number="CMAU1234567",
            tracking_url="https://www.cma-cgm.com/ebusiness/tracking",
            forwarder_name="Transit Radès",
            eta=today + timedelta(days=4),
        )
        shipments.update(shipment, user=buyer, status="AT_CUSTOMS", customs_ref="DT-2026-0458")
    _late_work_order_part(org, users, today)
    # BC de Sousse envoyé il y a 4 jours ouvrés, sans accusé de réception.
    draft = (
        PurchaseOrder.objects.filter(organisation=org, status=S.DRAFT, site__code="SOU")
        .order_by("code")
        .first()
    )
    if draft is not None:
        try:
            draft = orders.send(draft, user=buyer, notify_supplier=False)
        except (BusinessRuleError, ValidationError):
            draft = None
        if draft is not None:
            day = today
            for _ in range(4):
                day -= timedelta(days=1)
                while day.weekday() >= 5:
                    day -= timedelta(days=1)
            _sent_on(draft, day)


def _reachable(company) -> bool:
    """Le fournisseur a une adresse d'envoi (contact ou tiers) : un BC peut lui être envoyé."""
    return bool(orders._primary_contact(company) or company.email)


def _row(line, received, accepted, nc_type, description) -> dict:
    return {
        "line": line,
        "quantity_received": D(received),
        "quantity_accepted": D(accepted),
        "nc_type": nc_type,
        "nc_description": description,
    }


def _late_work_order_part(org, users, today: date) -> None:
    """La DA née d'un OT (lot 9) est commandée ; la date promise est reportée puis dépassée ; l'OT
    passe en attente de pièces."""
    from apps.work.models import BaseState, WorkOrderStatus
    from apps.work.services.workflow import apply_transition

    buyer, admin = users["acheteur"], users["admin"]
    request = (
        PurchaseRequest.objects.filter(
            organisation=org, origin=RequestOrigin.WORK_ORDER, status=PurchaseRequestStatus.APPROVED
        )
        .order_by("code")
        .first()
    )
    if request is None:
        return
    candidates = list(
        Company.objects.filter(organisation=org, is_import=False)
        .exclude(status=CompanyStatus.BLOCKED)
        .order_by("name")
    )
    preferred = [row for row in candidates if row.name == "Hydraulique Sfax Services"]
    supplier = next(
        (row for row in preferred + candidates if _reachable(row)),
        None,
    )
    if supplier is None:
        return
    order = orders.from_request_lines(list(request.lines.all()), supplier=supplier, user=buyer)
    for line in order.lines.all():
        if not line.unit_price:
            line.unit_price = D("185.0000")
            orders.save_line(line, user=buyer)
    order = orders.send(order, user=buyer, notify_supplier=False)
    order = _sent_on(order, today - timedelta(days=15))
    order = _confirm(order, buyer, {0: today - timedelta(days=12)}, today - timedelta(days=14))
    line = order.lines.order_by("created_at").first()
    tracking.reschedule(
        line, user=buyer, new_date=today - timedelta(days=5), reason="Rupture chez le fabricant"
    )
    OrderFollowUp.objects.filter(
        purchase_order=order, event_type=FollowUpEvent.DATE_CHANGED
    ).update(occurred_at=_at(today - timedelta(days=13), 11))
    for days in (5, 3):
        tracking.log(
            order,
            FollowUpEvent.REMINDER,
            line=line,
            automatic=True,
            channel=FollowUpChannel.EMAIL,
            at=_at(today - timedelta(days=days), 8),
        )
    PurchaseOrderLine.objects.filter(pk=line.pk).update(
        reminder_count=2, last_reminder_at=_at(today - timedelta(days=3), 8)
    )
    work_order = request.work_order
    target = WorkOrderStatus.objects.filter(
        organisation=org, base_state=BaseState.WAITING_PARTS
    ).first()
    if work_order is not None and target is not None:
        try:
            apply_transition(
                work_order,
                to_status=target,
                user=admin,
                comment=f"Kit de joints commandé ({order.code}), livraison en retard.",
            )
        except (BusinessRuleError, ValidationError, PermissionDenied):  # l'OT reste planifié
            pass


@transaction.atomic
def seed_tracking(org: Organisation) -> str:
    """Idempotent : ne fait rien si l'organisation a déjà une réception."""
    if Receipt.objects.filter(purchase_order__organisation=org).exists():
        return _summary(org)
    users = {
        user.email.split("@")[0].split(".")[0]: user
        for user in User.objects.filter(organisation=org, email__endswith="@demo.gmao")
    }
    if not {"acheteur", "magasinier", "admin"} <= set(users):
        return _summary(org)
    rng = random.Random(1010)  # noqa: S311 (jeu de démonstration)
    with suppressed():
        _history(org, users, _Codes(org), rng)
        _current(org, users)
    return _summary(org)
