"""Relances automatiques des fournisseurs (conception § 14.3, règle 22) : demande de confirmation,
rappel avant la date promise, relance le jour même puis à intervalle régulier, escalade.
Idempotentes : une seule relance par ligne et par jour ; rien un jour non ouvré."""

import logging
from collections import defaultdict
from datetime import date, datetime, timedelta

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.dates import business_days_between, is_business_day
from apps.common.exceptions import BusinessRuleError
from apps.core.models.notifications import EventType
from apps.core.rbac import users_with_perm
from apps.core.services.notifications import notify
from apps.purchasing.models import (
    OPEN_ORDER_STATES,
    FollowUpEvent,
    PurchaseOrder,
    PurchaseOrderLine,
)
from apps.purchasing.models.tracking import FollowUpChannel
from apps.purchasing.services.tracking import log

DEFAULT_POLICY = {
    "enabled": True,
    "confirmation_after": 2,  # jours ouvrés après l'envoi (ou la dernière demande)
    "before_due": 3,  # jours avant la date promise
    "repeat_every": 2,  # jours ouvrés entre deux relances une fois la date passée
    "escalate_after": 3,  # relances sans réponse avant l'escalade
}
HORIZON_DAYS = 90

logger = logging.getLogger(__name__)


def policy(organisation) -> dict:
    custom = (organisation.settings or {}).get("purchase_reminders") or {}
    return {**DEFAULT_POLICY, **{key: custom[key] for key in DEFAULT_POLICY if key in custom}}


def _sent_on(order: PurchaseOrder) -> date | None:
    return timezone.localdate(order.sent_at) if order.sent_at else order.ordered_on


def _pending(line: PurchaseOrderLine) -> bool:
    return (
        line.purchase_order.status in OPEN_ORDER_STATES
        and line.quantity_received < line.quantity_ordered
    )


def due_kind(line: PurchaseOrderLine, today: date, rules: dict | None = None) -> str | None:
    """Relance due ce jour pour la ligne : demande de confirmation, relance, ou rien."""
    order = line.purchase_order
    rules = rules or policy(order.organisation)
    if not rules["enabled"] or not _pending(line):
        return None
    last = timezone.localdate(line.last_reminder_at) if line.last_reminder_at else None
    if last is not None and last >= today:
        return None
    if line.promised_on is None:
        base = last or _sent_on(order)
        if base and business_days_between(base, today) >= rules["confirmation_after"]:
            return FollowUpEvent.CONFIRMATION_REQUESTED
        return None
    promised = line.promised_on
    before = promised - timedelta(days=rules["before_due"])
    if before <= today < promised and (last is None or last < before):
        return FollowUpEvent.REMINDER
    if today >= promised:
        if last is None or last < promised:
            return FollowUpEvent.REMINDER
        if business_days_between(last, today) >= rules["repeat_every"]:
            return FollowUpEvent.REMINDER
    return None


def next_reminder_on(line: PurchaseOrderLine, today: date | None = None) -> date | None:
    """Prochain jour ouvré où une relance partira (aujourd'hui compris s'il n'y en a pas eu)."""
    today = today or timezone.localdate()
    rules = policy(line.purchase_order.organisation)
    if not rules["enabled"] or not _pending(line):
        return None
    for offset in range(HORIZON_DAYS):
        day = today + timedelta(days=offset)
        if is_business_day(day) and due_kind(line, day, rules):
            return day
    return None


def _moment(today: date) -> datetime:
    return timezone.make_aware(datetime.combine(today, timezone.localtime().time()))


def _label(line: PurchaseOrderLine) -> str:
    name = line.item.name if line.item_id else line.description
    return f"{line.item.code} {name}" if line.item_id else name


def _message(order: PurchaseOrder, lines: list, *, confirmation: bool, comment: str = ""):
    from apps.purchasing.services.orders import recipients

    to = recipients(order)
    if not to:
        return None
    subject = (
        _("Demande de confirmation — BC %(code)s") if confirmation else _("Relance — BC %(code)s")
    ) % {"code": order.code}
    body = render_to_string(
        "purchasing/reminder_email.txt",
        {
            "order": order,
            "confirmation": confirmation,
            "comment": (comment or "").strip(),
            "lines": [
                {
                    "label": _label(line),
                    "remaining": line.remaining,
                    "promised_on": line.promised_on,
                }
                for line in lines
            ],
        },
    )
    return EmailMessage(
        subject=f"{subject} — {order.organisation.name}",
        body=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=to,
        cc=[order.buyer.email] if order.buyer.email else [],
    )


def _escalation_recipients(order: PurchaseOrder) -> list:
    from apps.people.models import Employee

    employee = Employee.objects.filter(user=order.buyer).select_related("manager__user").first()
    manager = employee.manager if employee is not None else None
    if manager is not None and manager.user_id and manager.user.is_active:
        return [manager.user]
    return list(users_with_perm("work.approve_workorder", order.site_id, order.organisation_id))


def _record(order, line, kind, *, user, moment, rules, automatic, comment="") -> None:
    line.reminder_count += 1
    line.last_reminder_at = moment
    line.updated_by = user
    line.save(update_fields=["reminder_count", "last_reminder_at", "updated_by", "updated_at"])
    log(
        order,
        kind,
        user=user,
        line=line,
        automatic=automatic,
        channel=FollowUpChannel.EMAIL,
        contact=order.supplier_contact,
        comment=comment,
        at=moment,
    )
    if line.reminder_count == rules["escalate_after"]:
        log(
            order,
            FollowUpEvent.ESCALATED,
            user=user,
            line=line,
            automatic=True,
            comment=_("%(count)s relances sans réponse") % {"count": line.reminder_count},
            at=moment,
        )
        notify(
            _escalation_recipients(order),
            EventType.PO_LATE,
            title=_("%(code)s : fournisseur sans réponse") % {"code": order.code},
            body=_("%(supplier)s — %(label)s : %(count)s relances sans réponse.")
            % {
                "supplier": order.supplier.name,
                "label": _label(line),
                "count": line.reminder_count,
            },
            link=f"/purchasing/orders/{order.pk}",
        )


def send_due_reminders(today: date | None = None) -> int:
    """Envoie les relances dues ce jour : un e-mail par BC regroupant ses lignes. Renvoie le nombre
    d'e-mails envoyés."""
    today = today or timezone.localdate()
    if not is_business_day(today):
        return 0
    lines = (
        PurchaseOrderLine.objects.filter(
            purchase_order__status__in=OPEN_ORDER_STATES,
            purchase_order__deleted_at__isnull=True,
        )
        .select_related(
            "item",
            "purchase_order__organisation",
            "purchase_order__supplier",
            "purchase_order__supplier_contact",
            "purchase_order__buyer",
            "purchase_order__site",
        )
        .order_by("purchase_order__code", "created_at")
    )
    by_order: dict = defaultdict(list)
    rules_of: dict = {}
    for line in lines:
        order = line.purchase_order
        rules = rules_of.setdefault(order.organisation_id, policy(order.organisation))
        kind = due_kind(line, today, rules)
        if kind:
            by_order[order.pk].append((line, kind))
    moment = _moment(today)
    sent = 0
    for due in by_order.values():
        order = due[0][0].purchase_order
        confirmation = all(kind == FollowUpEvent.CONFIRMATION_REQUESTED for _line, kind in due)
        message = _message(order, [line for line, _kind in due], confirmation=confirmation)
        if message is None:
            continue
        try:
            message.send()
        except Exception:  # noqa: BLE001 - un échec d'envoi n'arrête pas les autres (défaut 69)
            logger.exception("Relance du BC %s non envoyée", order.code)
            continue
        with transaction.atomic():
            for line, kind in due:
                _record(
                    order,
                    line,
                    kind,
                    user=None,
                    moment=moment,
                    rules=rules_of[order.organisation_id],
                    automatic=True,
                )
        sent += 1
    return sent


@transaction.atomic
def remind_now(order: PurchaseOrder, *, user, comment: str = "") -> int:
    """Relance immédiate par e-mail de toutes les lignes ouvertes du BC (acheteur)."""
    order = (
        PurchaseOrder.objects.select_for_update(of=("self",))
        .select_related("organisation", "supplier", "supplier_contact", "buyer", "site")
        .get(pk=order.pk)
    )
    if order.status not in OPEN_ORDER_STATES:
        raise BusinessRuleError(_("Ce BC n'est pas en cours chez le fournisseur."), code="not_open")
    lines = [
        line
        for line in order.lines.select_related("item")
        if line.quantity_received < line.quantity_ordered
    ]
    if not lines:
        raise BusinessRuleError(_("Plus rien n'est attendu sur ce BC."), code="nothing_open")
    for line in lines:
        line.purchase_order = order
    confirmation = all(line.promised_on is None for line in lines)
    message = _message(order, lines, confirmation=confirmation, comment=comment)
    if message is None:
        raise BusinessRuleError(
            _("Aucune adresse e-mail pour ce fournisseur (contact ou tiers)."), code="no_address"
        )
    moment = timezone.now()
    rules = policy(order.organisation)
    for line in lines:
        _record(
            order,
            line,
            FollowUpEvent.REMINDER,
            user=user,
            moment=moment,
            rules=rules,
            automatic=False,
            comment=comment,
        )
    transaction.on_commit(message.send)
    return len(lines)
