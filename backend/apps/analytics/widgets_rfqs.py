"""Widget d'accueil des demandes de prix (lot 21.1, E76), au format commun des widgets : demandes
brouillon ou envoyées, en retard de réponse d'abord, puis par date limite de réponse."""

from django.db.models import Count, Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.analytics import widgets as base
from apps.analytics.widgets_supply import _item, _moment
from apps.purchasing.models import OPEN_RFQ_STATES, InvitationStatus, Rfq, RfqStatus

VIEW_RFQ = "purchasing.view_rfq"


def rfqs_in_progress(user, filters) -> dict:
    today = timezone.localdate()
    site_ids = base._site_ids(user, VIEW_RFQ, filters)
    rows = (
        Rfq.objects.filter(status__in=OPEN_RFQ_STATES, site_id__in=site_ids)
        .annotate(
            invited=Count("suppliers", distinct=True),
            responses=Count(
                "suppliers",
                filter=Q(suppliers__status=InvitationStatus.RESPONDED),
                distinct=True,
            ),
            waiting=Count(
                "suppliers",
                filter=Q(suppliers__status=InvitationStatus.INVITED),
                distinct=True,
            ),
        )
        .prefetch_related("lines__item")
    )
    late = [
        rfq
        for rfq in rows
        if rfq.status == RfqStatus.SENT
        and rfq.response_due_on is not None
        and rfq.response_due_on < today
        and rfq.waiting
    ]
    late_ids = {rfq.pk for rfq in late}
    ordered = sorted(
        rows,
        key=lambda rfq: (
            rfq.pk not in late_ids,
            rfq.status != RfqStatus.SENT,
            rfq.response_due_on or today.max,
            rfq.code,
        ),
    )
    items = []
    for rfq in ordered[: base.LIMIT]:
        lines = list(rfq.lines.all())
        first = lines[0] if lines else None
        title = (first.item.name if first and first.item_id else first.description) if first else ""
        if len(lines) > 1:
            title = _("%(first)s + %(n)s autres") % {"first": title, "n": len(lines) - 1}
        detail = _("Réponses %(done)s / %(total)s") % {
            "done": rfq.responses,
            "total": rfq.invited,
        }
        items.append(
            _item(
                rfq.pk,
                "rfq",
                rfq.code,
                title,
                detail,
                state=rfq.status,
                date=_moment(rfq.response_due_on, user),
                overdue=rfq.pk in late_ids,
            )
        )
    sent = sum(1 for rfq in rows if rfq.status == RfqStatus.SENT)
    values = [
        base._value("late", _("En retard de réponse"), len(late)),
        base._value("sent", _("Envoyées"), sent),
        base._value("draft", _("Brouillons"), len(rows) - sent),
    ]
    return base._result("rfqs_in_progress", len(rows), items, values)
