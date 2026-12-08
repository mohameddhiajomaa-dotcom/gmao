"""Réapprovisionnement de démonstration (lot 11.3, E42).

Propositions de seuils calculées pour toutes les lignes stockées, puis appliquées (au plus quelques
lignes qui déclenchent tout de suite une DA : au-delà, la proposition reste à appliquer), deux
lignes forcées par la magasinière : une pièce vitale passe sous son stock de sécurité (alerte et
DA urgente), une ligne en point de commande sous son seuil. Deux lignes en méthode calendaire
arrivent à leur date de revue (si aucune n'est sous son niveau, une troisième ligne est forcée) ;
un OT planifié reçoit une pièce juste-à-temps dans sa fenêtre et un OT approuvé une pièce non
stockée (à la demande). Le moteur passe une fois : toutes les DA
automatiques naissent en brouillon. Aucun e-mail : l'alerte est déposée dans l'application."""

import zlib
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.models import EventType, Notification, Organisation, User
from apps.core.services.notifications import suppressed
from apps.inventory.models import (
    Item,
    ItemCriticality,
    ItemStock,
    ReplenishmentPolicy,
    StockPolicy,
    SupplyPolicy,
)
from apps.inventory.services import classification, replenishment
from apps.inventory.services.classification import effective_policy
from apps.purchasing.models import AUTO_ORIGINS, PurchaseRequest, RequestOrigin
from apps.purchasing.services import auto_requests
from apps.work.models import BaseState, WorkOrder, WorkOrderPart
from apps.work.services import resources

TRIGGER_BUDGET = 5  # lignes appliquées qui déclenchent une DA tout de suite (hors lignes forcées)
CALENDAR_DUE = 2
ON_DEMAND_MAX = 2


def _summary(org) -> str:
    policies = ReplenishmentPolicy.objects.filter(item_stock__warehouse__site__organisation=org)
    if not policies.exists():
        return "réapprovisionnement : aucun"
    automatic = PurchaseRequest.objects.filter(organisation=org, origin__in=AUTO_ORIGINS)
    return (
        f"réapprovisionnement : {policies.filter(applied_at__isnull=False).count()} seuils "
        f"appliqués sur {policies.count()} ({policies.filter(is_manual=True).count()} forcés), "
        f"{automatic.count()} DA automatiques en brouillon"
    )


def _triggers(row: ReplenishmentPolicy) -> bool:
    """La ligne déclencherait-elle une DA dès que ses seuils proposés seraient appliqués ?"""
    line = row.item_stock
    computed = row.computed
    available = line.qty_available
    safety = Decimal(computed.get("safety_stock") or 0)
    if line.item.criticality == ItemCriticality.VITAL and safety > 0 and available < safety:
        return True
    point = computed.get("reorder_point")
    return (
        computed.get("policy") == SupplyPolicy.REORDER_POINT
        and point is not None
        and available + line.qty_on_order < Decimal(point)
    )


def _apply(rows, user, today) -> tuple[list[ReplenishmentPolicy], bool]:
    applied, budget, due = [], TRIGGER_BUDGET, CALENDAR_DUE
    settings = None
    for row in rows:
        if _triggers(row):
            if budget == 0:
                continue  # la proposition attend le magasinier
            budget -= 1
        replenishment.apply(row, user=user)
        if row.computed.get("policy") == SupplyPolicy.CALENDAR:
            settings = settings or replenishment.settings_for(
                row.item_stock.warehouse.site.organisation
            )
            period = row.review_period_days or int(settings["calendar_period_days"])
            line = row.item_stock
            short = row.order_up_to is not None and row.order_up_to > (
                line.qty_available + line.qty_on_order
            )
            if due > 0 and short:
                age, due = period, due - 1
            else:  # revue récente, stable d'un passage à l'autre
                age = zlib.crc32(str(line.item.code).encode()) % max(period - 1, 1)
            ReplenishmentPolicy.objects.filter(pk=row.pk).update(
                last_reviewed_on=today - timedelta(days=age)
            )
        applied.append(row)
    return applied, due < CALENDAR_DUE


def _calendar_fallback(rows, user, today) -> None:
    """Aucune ligne calendaire n'est à recompléter à sa date de revue : la magasinière force le
    niveau d'une ligne au-dessus du stock (troisième ligne forcée), revue due aujourd'hui."""
    row = next(
        (row for row in rows if effective_policy(row.item_stock.item) == SupplyPolicy.CALENDAR),
        None,
    )
    if row is None:
        return
    line = row.item_stock
    level = line.qty_available + line.qty_on_order + 5
    replenishment.force(row, user=user, order_up_to=level, max_qty=level)
    settings = replenishment.settings_for(line.warehouse.site.organisation)
    period = row.review_period_days or int(settings["calendar_period_days"])
    ReplenishmentPolicy.objects.filter(pk=row.pk).update(
        last_reviewed_on=today - timedelta(days=period)
    )


def _force(rows, user) -> None:
    """Deux lignes forcées : une pièce vitale sous son stock de sécurité, une ligne en point de
    commande sous son seuil."""
    vital = next(
        (
            row
            for row in rows
            if row.item_stock.item.criticality == ItemCriticality.VITAL
            and row.item_stock.qty_available >= 2
        ),
        None,
    )
    if vital is not None:
        safety = vital.item_stock.qty_available + 1
        replenishment.force(
            vital, user=user, safety_stock=safety, reorder_point=safety + 2, max_qty=safety + 12
        )
    point = next(
        (
            row
            for row in rows
            if row is not vital
            and effective_policy(row.item_stock.item) == SupplyPolicy.REORDER_POINT
            and row.item_stock.item.criticality != ItemCriticality.VITAL
            and row.item_stock.qty_on_order == 0
            and row.item_stock.qty_available >= 1
        ),
        None,
    )
    if point is not None:
        level = point.item_stock.qty_available + 1
        replenishment.force(
            point, user=user, safety_stock=Decimal(1), reorder_point=level, max_qty=level + 10
        )


def _work_order(org, state) -> WorkOrder | None:
    return (
        WorkOrder.objects.filter(organisation=org, base_state=state, deleted_at__isnull=True)
        .order_by("code")
        .first()
    )


def _just_in_time_part(org, user, today) -> None:
    """Pièce juste-à-temps sur l'OT planifié, dont la date de commande est aujourd'hui."""
    planned = _work_order(org, BaseState.PLANNED)
    if planned is None:
        return
    site_lines = ItemStock.objects.filter(
        warehouse__site=planned.site,
        warehouse__is_default=True,
        item__stock_policy=StockPolicy.STOCKED,
        item__deleted_at__isnull=True,
    ).select_related("item__classification", "warehouse")
    line = next(
        (
            row
            for row in site_lines.order_by("item__code")
            if effective_policy(row.item) == SupplyPolicy.JUST_IN_TIME
        ),
        None,
    )
    if line is None:
        line = (
            site_lines.filter(item__criticality=ItemCriticality.STANDARD)
            .order_by("item__code")
            .first()
        )
        if line is None:
            return
        classification.set_policy(line.item, user=user, supply_policy=SupplyPolicy.JUST_IN_TIME)
    settings = replenishment.settings_for(org)
    lead, _source = replenishment.lead_time(line.item, settings)
    if planned.planned_start is None:
        start = timezone.make_aware(datetime.combine(today + timedelta(days=lead), time(hour=8)))
        WorkOrder.objects.filter(pk=planned.pk).update(planned_start=start)
        planned.refresh_from_db()
    resources.save_part(
        WorkOrderPart(
            work_order=planned,
            item=line.item,
            warehouse=line.warehouse,
            quantity_planned=max(line.qty_available, Decimal(0)) + 2,
        ),
        user=user,
    )


def _on_demand_part(org, user) -> WorkOrderPart | None:
    """Pièce non stockée sur l'OT approuvé : achat à la demande."""
    approved = _work_order(org, BaseState.APPROVED)
    item = (
        Item.objects.filter(
            organisation=org, stock_policy=StockPolicy.NON_STOCKED, deleted_at__isnull=True
        )
        .order_by("code")
        .first()
    )
    if approved is None or item is None:
        return None
    return resources.save_part(
        WorkOrderPart(work_order=approved, item=item, quantity_planned=Decimal(2)), user=user
    )


def _alerts(org) -> None:
    """Alerte de la règle 10 dans l'application (le jeu n'envoie pas d'e-mail)."""
    for request in PurchaseRequest.objects.filter(
        organisation=org, origin=RequestOrigin.SAFETY_STOCK
    ).prefetch_related("lines__item", "lines__warehouse"):
        row = request.lines.first()
        recipients = auto_requests.alert_recipients(row.warehouse)
        for user in recipients:
            Notification.objects.create(
                recipient=user,
                event_type=EventType.SAFETY_STOCK,
                title=f"URGENT — {row.item.code} sous son stock de sécurité ({row.warehouse.code})",
                body=f"{row.item.name} : DA urgente {request.code} en brouillon "
                "vers le fournisseur principal.",
                link=f"/purchasing/requests/{request.pk}",
                in_app=True,
                email=False,
            )


@transaction.atomic
def seed_replenishment(org: Organisation) -> str:
    """Idempotent : ne fait rien si une ligne de l'organisation a déjà des seuils."""
    if ReplenishmentPolicy.objects.filter(item_stock__warehouse__site__organisation=org).exists():
        return _summary(org)
    storekeeper = User.objects.filter(organisation=org, email="magasinier@demo.gmao").first()
    if storekeeper is None:
        return _summary(org)
    today = timezone.localdate()
    with suppressed():
        replenishment.recompute_all(org, today=today, apply_first=False)
        rows = list(
            ReplenishmentPolicy.objects.filter(item_stock__warehouse__site__organisation=org)
            .select_related("item_stock__item__classification", "item_stock__warehouse__site")
            .order_by("item_stock__warehouse__code", "item_stock__item__code")
        )
        applied, calendar_ready = _apply(rows, storekeeper, today)
        _force(applied, storekeeper)
        if not calendar_ready:
            _calendar_fallback(applied, storekeeper, today)
        _just_in_time_part(org, storekeeper, today)
        on_demand = _on_demand_part(org, storekeeper)
        for row in applied:
            auto_requests.check(row.item_stock)
        auto_requests.calendar_review(today)
        auto_requests.just_in_time(today)
        if on_demand is not None:
            auto_requests.on_demand(on_demand)
        created = 0
        for part in WorkOrderPart.objects.filter(
            work_order__organisation=org,
            work_order__base_state__in=auto_requests.ON_DEMAND_STATES,
        ).order_by("created_at"):
            if created >= ON_DEMAND_MAX:
                break
            if auto_requests.on_demand(part) is not None:
                created += 1
        _alerts(org)
    return _summary(org)
