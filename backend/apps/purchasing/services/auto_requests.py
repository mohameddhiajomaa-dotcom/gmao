"""DA automatiques (SPEC 10.4, 11.4, règles 9 et 10, lot 11.3, E42).

Quatre politiques par article (lot 11.1) :
- point de commande (règle 9) : après un mouvement ou une réservation, si disponible + en
  commande < point de commande et qu'aucune DA n'est ouverte ;
- méthode calendaire : chaque jour, les lignes dont la date de revue est atteinte sont
  recomplétées jusqu'au niveau ;
- juste-à-temps et à la demande : sur les besoins des OT (tâche 4).
Règle 10 (toutes politiques) : une pièce vitale sous son stock de sécurité déclenche une alerte
de haute priorité (une fois par passage sous le seuil) et une DA urgente.

Toutes les DA automatiques naissent en brouillon : l'acheteur ou le magasinier les vérifie et les
soumet."""

import logging
import math
from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.dates import is_business_day
from apps.core.models import EventType, SiteMembership, User
from apps.core.services.notifications import notify
from apps.inventory.models import (
    ItemCriticality,
    ItemStock,
    ReplenishmentPolicy,
    StockPolicy,
    SupplyPolicy,
)
from apps.inventory.models.replenishment import OrderQtyRule
from apps.inventory.services import replenishment
from apps.inventory.services.classification import effective_policy
from apps.inventory.services.warehouses import default_warehouse
from apps.purchasing.models import (
    PurchaseRequest,
    PurchaseRequestLine,
    PurchaseRequestStatus,
    RequestOrigin,
    RequestPriority,
)
from apps.purchasing.services import requests as pr_services
from apps.purchasing.services.conditions import main_supplier

logger = logging.getLogger(__name__)
ZERO = Decimal(0)
S = PurchaseRequestStatus
PENDING_STATES = (S.DRAFT, S.SUBMITTED, S.APPROVED)
ALERT_ROLES = ("storekeeper", "buyer", "maintenance_manager")


def role_holders(site, codes) -> "list[User]":
    memberships = SiteMembership.objects.filter(role__code__in=codes).filter(
        Q(site__isnull=True) | Q(site=site)
    )
    return User.objects.filter(
        pk__in=memberships.values("user_id"), is_active=True, organisation_id=site.organisation_id
    ).order_by("date_joined", "email")


def requester(warehouse) -> User | None:
    """Demandeur des DA automatiques : le responsable du magasin (il vérifie et soumet la DA
    brouillon), sinon un administrateur (retour du 2026-11-16)."""
    manager = warehouse.manager
    if manager is not None and manager.user_id is not None and manager.user.is_active:
        return manager.user
    return role_holders(warehouse.site, ("admin",)).first()


def has_open_request(item_stock, *, urgent: bool = False) -> bool:
    """DA brouillon, soumise ou approuvée pour l'article et le magasin, ou quantité en
    commande ; `urgent` : seule une DA urgente ouverte compte."""
    lines = PurchaseRequestLine.objects.filter(
        item_id=item_stock.item_id,
        warehouse_id=item_stock.warehouse_id,
        purchase_request__deleted_at__isnull=True,
        purchase_request__status__in=PENDING_STATES,
    )
    if urgent:
        return lines.filter(purchase_request__priority=RequestPriority.URGENT).exists()
    return lines.exists() or item_stock.qty_on_order > 0


def _up(value) -> Decimal:
    return Decimal(math.ceil(Decimal(value) - Decimal("0.0005")))


UNSET = object()


def _round_up(value: Decimal, step: Decimal) -> Decimal:
    if step <= 0:
        return value
    return Decimal(math.ceil(value / step - Decimal("0.0000005"))) * step


def packaging(item, condition=UNSET) -> dict | None:
    """Conditionnement du fournisseur principal (retour du 2026-11-16) : conditionnement et
    minimum de commande en unités d'achat, et leur équivalent en unités de sortie (facteur de
    l'article, sauf si le fournisseur vend à l'unité de sortie)."""
    if condition is UNSET:
        condition = main_supplier(item)
    if condition is None:
        return None
    sells_stock_unit = condition.purchase_unit_id == item.stock_unit_id
    factor = Decimal(1) if sells_stock_unit else (item.purchase_factor or Decimal(1))
    unit = condition.purchase_unit or item.purchase_unit or item.stock_unit
    pack = condition.pack_quantity or Decimal(1)
    minimum = condition.min_order_qty or ZERO
    return {
        "supplier": condition.supplier_id,
        "supplier_name": condition.supplier.name,
        "purchase_unit": unit.code if unit is not None else "",
        "factor": factor,
        "pack_quantity": pack,
        "min_order_qty": minimum,
        "pack_stock_qty": pack * factor,
        "min_stock_qty": minimum * factor,
    }


def order_quantity(policy: ReplenishmentPolicy, item_stock, *, condition=UNSET) -> Decimal:
    """Quantité de Wilson (sinon quantité fixe, sinon jusqu'au stock max), assez pour repasser le
    point de commande, au moins 1 ; puis au moins le minimum du fournisseur principal et en
    conditionnements entiers (unités de sortie)."""
    # Lot 20.2 : les unités en réparation reviendront (règle 9, pas la règle 10).
    position = item_stock.qty_available + item_stock.qty_on_order + item_stock.qty_in_repair
    rule = policy.order_qty_rule
    quantity = None
    if rule == OrderQtyRule.EOQ and policy.eoq:
        quantity = policy.eoq
    elif rule == OrderQtyRule.FIXED and policy.fixed_order_qty:
        quantity = policy.fixed_order_qty
    if quantity is None and policy.max_qty is not None:
        quantity = policy.max_qty - position
    floor = (policy.reorder_point or policy.safety_stock or ZERO) - position
    quantity = _up(max(quantity or ZERO, floor, Decimal(1)))
    return apply_packaging(quantity, packaging(item_stock.item, condition))


def apply_packaging(quantity: Decimal, packing: dict | None) -> Decimal:
    if packing is None:
        return quantity
    quantity = max(quantity, packing["min_stock_qty"])
    return _round_up(quantity, packing["pack_stock_qty"]).normalize() + Decimal("0.000")


def _create(item_stock, *, origin, quantity, priority=RequestPriority.NORMAL, why="", **fields):
    user = requester(item_stock.warehouse)
    if user is None:
        logger.warning("DA automatique impossible : aucun demandeur pour %s", item_stock.pk)
        return None
    condition = main_supplier(item_stock.item)
    return pr_services.create_request(
        user=user,
        site=item_stock.warehouse.site,
        origin=origin,
        priority=priority,
        preferred_supplier=condition.supplier if condition is not None else None,
        justification=why,
        lines=[{"item": item_stock.item, "quantity": quantity, "warehouse": item_stock.warehouse}],
        **fields,
    )


def _qty(value: Decimal) -> str:
    return f"{value.normalize():f}"


def alert_recipients(warehouse) -> list[User]:
    """Magasiniers, acheteurs et responsables maintenance du site, et le responsable du
    magasin."""
    users = list(role_holders(warehouse.site, ALERT_ROLES))
    manager = warehouse.manager
    if manager is not None and manager.user_id and manager.user.is_active:
        if manager.user_id not in {user.pk for user in users}:
            users.append(manager.user)
    return users


def _safety(line, policy) -> PurchaseRequest | None:
    """Règle 10 : alerte une fois par passage sous le seuil, DA urgente sauf s'il y en a une."""
    item = line.item
    safety = policy.safety_stock
    if item.criticality != ItemCriticality.VITAL or not safety or safety <= 0:
        return None
    available = line.qty_available
    if available >= safety:
        if policy.safety_alert_at is not None:
            policy.safety_alert_at = None
            policy.save(update_fields=["safety_alert_at", "updated_at"])
        return None
    request = None
    if not has_open_request(line, urgent=True):
        request = _create(
            line,
            origin=RequestOrigin.SAFETY_STOCK,
            priority=RequestPriority.URGENT,
            quantity=order_quantity(policy, line),
            why=_("Pièce vitale sous son stock de sécurité (règle 10)."),
        )
    if policy.safety_alert_at is None:
        values = {
            "code": item.code,
            "name": item.name,
            "warehouse": line.warehouse.code,
            "available": _qty(available),
            "safety": _qty(safety),
        }
        notify(
            alert_recipients(line.warehouse),
            EventType.SAFETY_STOCK,
            title=_("URGENT — %(code)s sous son stock de sécurité (%(warehouse)s)") % values,
            body=_(
                "%(name)s : disponible %(available)s, stock de sécurité %(safety)s. "
                "DA urgente en brouillon vers le fournisseur principal."
            )
            % values,
            link=f"/purchasing/requests/{request.pk}" if request else f"/items/{item.pk}",
        )
        policy.safety_alert_at = timezone.now()
        policy.save(update_fields=["safety_alert_at", "updated_at"])
    return request


@transaction.atomic
def check(item_stock) -> PurchaseRequest | None:
    """Règles 9 et 10 pour une ligne de stock ; idempotent (verrou sur la ligne)."""
    line = (
        ItemStock.objects.select_for_update(of=("self",))
        .select_related("item__classification", "warehouse__site", "warehouse__manager__user")
        .filter(pk=item_stock.pk)
        .first()
    )
    if line is None:
        return None
    item = line.item
    if item.deleted_at is not None or item.stock_policy != StockPolicy.STOCKED:
        return None
    policy = ReplenishmentPolicy.objects.filter(item_stock=line).first()
    if policy is None or policy.computed_at is None:
        # Ligne jamais réglée : la proposition devient ses seuils (retour du 2026-11-16).
        policy = replenishment.recompute(line)
    urgent = _safety(line, policy)
    if urgent is not None:
        return urgent
    if effective_policy(item) != SupplyPolicy.REORDER_POINT or policy.reorder_point is None:
        return None
    if line.qty_available + line.qty_on_order + line.qty_in_repair >= policy.reorder_point:
        return None
    if has_open_request(line):
        return None
    return _create(
        line,
        origin=RequestOrigin.REORDER,
        quantity=order_quantity(policy, line),
        why=_("Disponible sous le point de commande (règle 9)."),
    )


def check_line(item_stock_id) -> None:
    """Appelée après la validation d'un mouvement ou d'une réservation (`on_commit`)."""
    check(ItemStock(pk=item_stock_id))


def _period(policy, settings) -> int:
    return policy.review_period_days or int(settings["calendar_period_days"])


def calendar_review(today: date | None = None) -> int:
    """Méthode calendaire : à la date de revue, DA jusqu'au niveau de recomplètement si
    positive ; la date de revue est enregistrée dans tous les cas. Renvoie le nombre de DA."""
    today = today or timezone.localdate()
    created = 0
    rows = ReplenishmentPolicy.objects.filter(
        item_stock__item__deleted_at__isnull=True,
        item_stock__item__stock_policy=StockPolicy.STOCKED,
        order_up_to__isnull=False,
    ).select_related("item_stock__item__classification", "item_stock__warehouse__site")
    settings_cache: dict = {}
    for row in rows:
        line = row.item_stock
        if effective_policy(line.item) != SupplyPolicy.CALENDAR:
            continue
        organisation_id = line.warehouse.site.organisation_id
        if organisation_id not in settings_cache:
            settings_cache[organisation_id] = replenishment.settings_for(
                line.warehouse.site.organisation
            )
        due = (
            row.last_reviewed_on is None
            or row.last_reviewed_on + timedelta(days=_period(row, settings_cache[organisation_id]))
            <= today
        )
        if due and _review(row, today):
            created += 1
    return created


@transaction.atomic
def _review(row, today: date) -> bool:
    line = ItemStock.objects.select_for_update(of=("self",)).get(pk=row.item_stock_id)
    line.item = row.item_stock.item
    line.warehouse = row.item_stock.warehouse
    quantity = row.order_up_to - (line.qty_available + line.qty_on_order + line.qty_in_repair)
    request = None
    if quantity > 0 and not has_open_request(line):
        request = _create(
            line,
            origin=RequestOrigin.CALENDAR,
            quantity=_up(quantity),
            why=_("Revue calendaire : recomplètement jusqu'au niveau %(level)s.")
            % {"level": _qty(row.order_up_to)},
        )
    ReplenishmentPolicy.objects.filter(pk=row.pk).update(last_reviewed_on=today)
    return request is not None


# Juste-à-temps et à la demande (tâche 4) : besoins des OT.

JIT_STATES = ("APPROVED", "PLANNED", "WAITING_PARTS")
ON_DEMAND_STATES = ("APPROVED", "PLANNED")


def _minus_business_days(day: date, n: int) -> date:
    current, remaining = day, n
    while remaining > 0:
        current -= timedelta(days=1)
        if is_business_day(current):
            remaining -= 1
    return current


def order_by_date(part, *, lead_days: int, margin_days: int) -> date | None:
    """Date de commande : début prévu de l'OT − délai − marge en jours ouvrés ; None sans début
    prévu."""
    start = part.work_order.planned_start
    if start is None:
        return None
    day = timezone.localtime(start).date() - timedelta(days=int(lead_days))
    return _minus_business_days(day, int(margin_days))


def _from_part(part, origin: str, why: str) -> PurchaseRequest | None:
    """DA brouillon pour le besoin non couvert d'une pièce d'OT, sauf DA ouverte liée."""
    if pr_services.has_open_request_for_part(part):
        return None
    _destination, needed = pr_services.part_need(part)
    if needed <= 0:
        return None
    work_order = part.work_order
    warehouse = part.warehouse or default_warehouse(work_order.site)
    user = requester(warehouse) if warehouse is not None else None
    if user is None:
        user = (
            role_holders(work_order.site, ("storekeeper",)).first()
            or role_holders(work_order.site, ("admin",)).first()
        )
    if user is None:
        logger.warning("DA automatique impossible : aucun demandeur pour la pièce %s", part.pk)
        return None
    condition = main_supplier(part.item)
    return pr_services.from_work_order_part(
        part,
        user=user,
        origin=origin,
        preferred_supplier=condition.supplier if condition is not None else None,
        justification=why,
    )


def _parts(states):
    from apps.work.models import WorkOrderPart

    return WorkOrderPart.objects.filter(
        item__isnull=False,
        item__deleted_at__isnull=True,
        work_order__deleted_at__isnull=True,
        work_order__base_state__in=states,
    ).select_related("item__classification", "warehouse", "work_order__site__organisation")


def just_in_time(today: date | None = None) -> int:
    """Pièces d'OT (approuvé, planifié, en attente de pièces) d'articles en juste-à-temps dont la
    date de commande est atteinte : DA brouillon du besoin non couvert. Renvoie le nombre de DA."""
    today = today or timezone.localdate()
    created = 0
    settings_cache: dict = {}
    for part in _parts(JIT_STATES).filter(work_order__planned_start__isnull=False):
        if effective_policy(part.item) != SupplyPolicy.JUST_IN_TIME:
            continue
        organisation = part.work_order.site.organisation
        if organisation.pk not in settings_cache:
            settings_cache[organisation.pk] = replenishment.settings_for(organisation)
        settings = settings_cache[organisation.pk]
        lead, _source = replenishment.lead_time(part.item, settings)
        day = order_by_date(part, lead_days=lead, margin_days=int(settings["jit_margin_days"]))
        if day is None or day > today:
            continue
        with transaction.atomic():
            if _from_part(
                part,
                RequestOrigin.JUST_IN_TIME,
                _("Juste-à-temps : besoin de l'OT %(code)s, commande au plus tard le %(day)s.")
                % {"code": part.work_order.code, "day": day.strftime("%d/%m/%Y")},
            ):
                created += 1
    return created


def _is_on_demand(item) -> bool:
    return item.stock_policy == StockPolicy.NON_STOCKED or (
        effective_policy(item) == SupplyPolicy.ON_DEMAND
    )


@transaction.atomic
def on_demand(part) -> PurchaseRequest | None:
    """Article à la demande (ou non stocké) sur un OT approuvé ou planifié : DA brouillon du
    besoin non couvert par le stock, sauf DA ouverte liée à la pièce."""
    if part.item_id is None or part.item.deleted_at is not None:
        return None
    if part.work_order.base_state not in ON_DEMAND_STATES or part.work_order.deleted_at:
        return None
    if not _is_on_demand(part.item):
        return None
    return _from_part(
        part,
        RequestOrigin.ON_DEMAND,
        _("À la demande : besoin de l'OT %(code)s.") % {"code": part.work_order.code},
    )


def on_demand_part(part_id) -> None:
    """Appelée après l'ajout ou la modification d'une pièce d'OT, ou l'approbation de l'OT."""
    part = _parts(ON_DEMAND_STATES).filter(pk=part_id).first()
    if part is not None:
        on_demand(part)


def daily(today: date | None = None) -> int:
    """Passage quotidien : méthode calendaire et juste-à-temps."""
    return calendar_review(today) + just_in_time(today)


# Propositions de réapprovisionnement (tâche 5) : ce qui est à commander aujourd'hui.

REASON_ORIGIN = {
    "REORDER_POINT": RequestOrigin.REORDER,
    "CALENDAR": RequestOrigin.CALENDAR,
    "JUST_IN_TIME": RequestOrigin.JUST_IN_TIME,
    "ON_DEMAND": RequestOrigin.ON_DEMAND,
    "SAFETY_STOCK": RequestOrigin.SAFETY_STOCK,
}


class _Lookups:
    """Données des propositions chargées en lots (quelques requêtes en tout, pas par ligne) :
    fournisseur principal de chaque article, DA ouverte par article et magasin, par pièce."""

    def __init__(self, organisation):
        from apps.purchasing.models import SupplierItem

        self.conditions: dict = {}
        for row in (
            SupplierItem.objects.filter(item__organisation=organisation, is_active=True)
            .select_related("supplier", "purchase_unit")
            .order_by("item_id", "preference_rank", "supplier__name")
        ):
            self.conditions.setdefault(row.item_id, row)
        self.by_line: dict = {}
        self.by_part: dict = {}
        for line in (
            PurchaseRequestLine.objects.filter(
                purchase_request__organisation=organisation,
                purchase_request__deleted_at__isnull=True,
                purchase_request__status__in=pr_services.OPEN_STATES,
            )
            .select_related("purchase_request")
            .order_by("-purchase_request__created_at")
        ):
            request = line.purchase_request
            if line.work_order_part_id:
                self.by_part.setdefault(line.work_order_part_id, request)
            if request.status in PENDING_STATES and line.item_id and line.warehouse_id:
                self.by_line.setdefault((line.item_id, line.warehouse_id), request)

    def condition(self, item):
        return self.conditions.get(item.pk)


def _row(*, key, reason, item, policy, warehouse, quantity, request, condition, **extra) -> dict:
    packing = packaging(item, condition)
    return {
        "key": key,
        "reason": reason,
        "policy": policy,
        "item": item.pk,
        "item_code": item.code,
        "item_name": item.name,
        "criticality": item.criticality,
        "warehouse": warehouse.pk if warehouse is not None else None,
        "warehouse_code": warehouse.code if warehouse is not None else None,
        "proposed_qty": apply_packaging(_up(quantity), packing),
        "pack_stock_qty": packing["pack_stock_qty"] if packing else None,
        "main_supplier": condition.supplier_id if condition is not None else None,
        "main_supplier_name": condition.supplier.name if condition is not None else None,
        "open_request": (
            {"id": request.pk, "code": request.code, "status": request.status}
            if request is not None
            else None
        ),
        "urgent": reason == "SAFETY_STOCK",
        **extra,
    }


def _line_proposal(row, today, settings, lookups: _Lookups) -> dict | None:
    line = row.item_stock
    item = line.item
    condition = lookups.condition(item)
    policy = effective_policy(item)
    available = line.qty_available
    position = available + line.qty_on_order + line.qty_in_repair
    reason = threshold = quantity = None
    if (
        item.criticality == ItemCriticality.VITAL
        and row.safety_stock
        and row.safety_stock > 0
        and available < row.safety_stock
    ):
        reason, threshold = "SAFETY_STOCK", row.safety_stock
    elif policy == SupplyPolicy.REORDER_POINT and row.reorder_point is not None:
        if position < row.reorder_point:
            reason, threshold = "REORDER_POINT", row.reorder_point
    elif policy == SupplyPolicy.CALENDAR and row.order_up_to is not None:
        due = (
            row.last_reviewed_on is None
            or row.last_reviewed_on + timedelta(days=_period(row, settings)) <= today
        )
        if due and row.order_up_to - position > 0:
            reason, threshold, quantity = "CALENDAR", row.order_up_to, row.order_up_to - position
    if reason is None:
        return None
    # Une ligne déjà couverte en partie par une commande en route reste proposée (retour du
    # 2026-11-16) : l'en-commande est affiché et déjà déduit de la quantité.
    if quantity is None:
        quantity = order_quantity(row, line, condition=condition)
    return _row(
        key=f"line:{line.pk}",
        reason=reason,
        item=item,
        policy=policy,
        warehouse=line.warehouse,
        quantity=quantity,
        request=lookups.by_line.get((line.item_id, line.warehouse_id)),
        condition=condition,
        item_stock=line.pk,
        work_order_part=None,
        work_order_code=None,
        site=line.warehouse.site_id,
        qty_available=available,
        qty_on_order=line.qty_on_order,
        threshold=threshold,
        needed_by=None,
        _line=line,
    )


def _part_proposal(part, today, settings, lookups: _Lookups) -> dict | None:
    item = part.item
    condition = lookups.condition(item)
    policy = effective_policy(item)
    if _is_on_demand(item):
        if part.work_order.base_state not in ON_DEMAND_STATES:
            return None
        reason = "ON_DEMAND"
    elif policy == SupplyPolicy.JUST_IN_TIME:
        lead, _source = replenishment.lead_time(item, settings, condition=condition)
        day = order_by_date(part, lead_days=lead, margin_days=int(settings["jit_margin_days"]))
        if day is None or day > today:
            return None
        reason = "JUST_IN_TIME"
    else:
        return None
    destination, needed = pr_services.part_need(part)
    if needed <= 0:
        return None
    line = (
        ItemStock.objects.filter(item=item, warehouse=destination).first()
        if destination is not None
        else None
    )
    start = part.work_order.planned_start or part.work_order.due_date
    return _row(
        key=f"part:{part.pk}",
        reason=reason,
        item=item,
        policy=policy,
        warehouse=destination,
        quantity=needed,
        request=lookups.by_part.get(part.pk),
        condition=condition,
        item_stock=line.pk if line is not None else None,
        work_order_part=part.pk,
        work_order_code=part.work_order.code,
        site=part.work_order.site_id,
        qty_available=line.qty_available if line is not None else ZERO,
        qty_on_order=line.qty_on_order if line is not None else ZERO,
        threshold=None,
        needed_by=timezone.localtime(start).date() if start else None,
        _part=part,
        _destination=destination,
    )


def proposals(
    organisation,
    *,
    site_ids=None,
    site=None,
    warehouse=None,
    policy=None,
    today: date | None = None,
) -> list[dict]:
    """Ce qui est à commander aujourd'hui selon chaque politique, avec la DA ouverte s'il y en a
    une. Les clés `_line`, `_part` et `_destination` restent internes."""
    today = today or timezone.localdate()
    settings = replenishment.settings_for(organisation)
    lookups = _Lookups(organisation)
    rows = []
    lines = ReplenishmentPolicy.objects.filter(
        item_stock__warehouse__site__organisation=organisation,
        item_stock__item__deleted_at__isnull=True,
        item_stock__item__stock_policy=StockPolicy.STOCKED,
    ).select_related(
        "item_stock__item__classification",
        "item_stock__item__stock_unit",
        "item_stock__item__purchase_unit",
        "item_stock__warehouse__site",
    )
    parts = _parts(ON_DEMAND_STATES + JIT_STATES).filter(
        work_order__site__organisation=organisation
    )
    if site_ids is not None:
        lines = lines.filter(item_stock__warehouse__site_id__in=list(site_ids))
        parts = parts.filter(work_order__site_id__in=list(site_ids))
    if site:
        lines = lines.filter(item_stock__warehouse__site_id=site)
        parts = parts.filter(work_order__site_id=site)
    if warehouse:
        lines = lines.filter(item_stock__warehouse_id=warehouse)
    for row in lines:
        proposal = _line_proposal(row, today, settings, lookups)
        if proposal is not None:
            rows.append(proposal)
    for part in parts.distinct():
        proposal = _part_proposal(part, today, settings, lookups)
        if proposal is None:
            continue
        if warehouse and str(proposal["warehouse"]) != str(warehouse):
            continue
        rows.append(proposal)
    if policy:
        rows = [row for row in rows if row["policy"] == policy]
    order = list(REASON_ORIGIN)
    rows.sort(key=lambda row: (not row["urgent"], order.index(row["reason"]), row["item_code"]))
    return rows


def public(row: dict) -> dict:
    return {key: value for key, value in row.items() if not key.startswith("_")}


@transaction.atomic
def create_from_proposals(organisation, keys, *, user, site_ids=None) -> list[PurchaseRequest]:
    """DA brouillon pour les propositions choisies sans DA ouverte, une par site et par
    origine ; le demandeur est l'utilisateur."""
    wanted = set(keys)
    groups: dict = {}
    for row in proposals(organisation, site_ids=site_ids):
        if row["key"] not in wanted or row["open_request"] is not None:
            continue
        groups.setdefault((row["site"], row["reason"]), []).append(row)
    return [_request_for(rows, reason, user) for (_site, reason), rows in groups.items()]


def _proposal_line(row) -> dict:
    if "_line" in row:
        line = row["_line"]
        return {"item": line.item, "quantity": row["proposed_qty"], "warehouse": line.warehouse}
    return {
        "item": row["_part"].item,
        "quantity": row["proposed_qty"],
        "warehouse": row["_destination"],
        "work_order_part": row["_part"],
    }


def _request_for(rows: list[dict], reason: str, user) -> PurchaseRequest:
    """Une DA pour les propositions d'un site et d'une origine : fournisseur souhaité et OT
    renseignés quand ils sont communs à toutes les lignes ; date souhaitée = la plus proche."""
    first = rows[0]
    site = first["_line"].warehouse.site if "_line" in first else first["_part"].work_order.site
    lines = [_proposal_line(row) for row in rows]
    suppliers = {row["main_supplier"] for row in rows}
    supplier = None
    if len(suppliers) == 1 and None not in suppliers:
        supplier = main_supplier(lines[0]["item"]).supplier
    work_orders = {row["_part"].work_order for row in rows if "_part" in row}
    work_order = None
    if len(work_orders) == 1 and all("_part" in row for row in rows):
        work_order = work_orders.pop()
    dates = [row["needed_by"] for row in rows if row["needed_by"]]
    urgent = reason == "SAFETY_STOCK"
    return pr_services.create_request(
        user=user,
        site=site,
        origin=REASON_ORIGIN[reason],
        priority=RequestPriority.URGENT if urgent else RequestPriority.NORMAL,
        preferred_supplier=supplier,
        needed_by=min(dates) if dates else None,
        work_order=work_order,
        justification=_("Créée depuis les propositions de réapprovisionnement."),
        lines=lines,
    )


def needs_for(line) -> list[dict]:
    """Prochains besoins des OT servis par cette ligne de stock (onglet « Réapprovisionnement »
    d'un article en juste-à-temps ou à la demande) : besoin non couvert et date de commande."""
    item = line.item
    organisation = line.warehouse.site.organisation
    settings = replenishment.settings_for(organisation)
    lead, _source = replenishment.lead_time(item, settings)
    jit = effective_policy(item) == SupplyPolicy.JUST_IN_TIME
    rows = []
    parts = _parts(JIT_STATES).filter(item=item, work_order__site_id=line.warehouse.site_id)
    for part in parts.order_by("work_order__planned_start", "created_at"):
        destination, needed = pr_services.part_need(part)
        if destination is not None and destination.pk != line.warehouse_id:
            continue
        request = (
            PurchaseRequest.objects.filter(
                deleted_at__isnull=True,
                status__in=pr_services.OPEN_STATES,
                lines__work_order_part=part,
            )
            .order_by("-created_at")
            .first()
        )
        if needed <= 0 and request is None:
            continue
        start = part.work_order.planned_start or part.work_order.due_date
        rows.append(
            {
                "work_order_part": part.pk,
                "work_order": part.work_order_id,
                "work_order_code": part.work_order.code,
                "needed_by": timezone.localtime(start).date() if start else None,
                "quantity_needed": max(needed, ZERO),
                "order_by": (
                    order_by_date(
                        part, lead_days=lead, margin_days=int(settings["jit_margin_days"])
                    )
                    if jit
                    else None
                ),
                "open_request": (
                    {"id": request.pk, "code": request.code, "status": request.status}
                    if request is not None
                    else None
                ),
            }
        )
    return rows
