"""Tâches des achats (lot 9)."""

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMessage


@shared_task(name="purchasing.alert_expiring_contracts")
def alert_expiring_contracts() -> int:
    from apps.purchasing.services.contracts import alert_expiring

    return alert_expiring()


@shared_task(name="purchasing.send_order_reminders")
def send_order_reminders() -> int:
    """Relances automatiques du jour (règle 22), tous les jours à 08:00."""
    from apps.purchasing.services.reminders import send_due_reminders

    return send_due_reminders()


@shared_task(name="purchasing.send_purchase_order")
def send_purchase_order(order_id: str) -> bool:
    """Envoie le BC en PDF au fournisseur (copie à l'acheteur)."""
    from apps.purchasing.models import PurchaseOrder
    from apps.purchasing.services.orders import recipients
    from apps.purchasing.services.pdf import purchase_order_pdf

    order = (
        PurchaseOrder.objects.select_related("organisation", "site", "supplier", "buyer")
        .filter(pk=order_id)
        .first()
    )
    if order is None or not recipients(order):
        return False
    organisation = order.organisation
    message = EmailMessage(
        subject=f"Bon de commande {order.code} — {organisation.name}",
        body=(
            f"Bonjour,\n\nVeuillez trouver ci-joint notre bon de commande {order.code}.\n"
            "Merci d'en accuser réception en indiquant votre date de livraison.\n\n"
            f"{order.buyer.full_name}\n{organisation.name} — {order.site.name}"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipients(order),
        cc=[order.buyer.email] if order.buyer.email else [],
    )
    message.attach(f"{order.code}.pdf", purchase_order_pdf(order), "application/pdf")
    message.send()
    return True


@shared_task(name="purchasing.send_rfq")
def send_rfq(rfq_supplier_id: str) -> bool:
    """Envoie la demande de prix en PDF au fournisseur consulté (copie à l'acheteur, lot 21)."""
    from apps.purchasing.models import RfqSupplier
    from apps.purchasing.services.pdf import rfq_pdf
    from apps.purchasing.services.rfqs import recipients

    row = (
        RfqSupplier.objects.select_related(
            "rfq__organisation", "rfq__site", "rfq__buyer", "supplier", "contact"
        )
        .filter(pk=rfq_supplier_id)
        .first()
    )
    if row is None or not recipients(row):
        return False
    rfq = row.rfq
    organisation = rfq.organisation
    due = rfq.response_due_on.strftime("%d/%m/%Y") if rfq.response_due_on else "—"
    message = EmailMessage(
        subject=f"Demande de prix {rfq.code} — {organisation.name}",
        body=(
            f"Bonjour,\n\nVeuillez trouver ci-joint notre demande de prix {rfq.code}.\n"
            f"Merci de nous adresser votre offre (prix, délai, validité) avant le {due}.\n\n"
            f"{rfq.buyer.full_name}\n{organisation.name} — {rfq.site.name}"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipients(row),
        cc=[rfq.buyer.email] if rfq.buyer.email else [],
    )
    message.attach(f"{rfq.code}.pdf", rfq_pdf(row), "application/pdf")
    message.send()
    return True


@shared_task(name="purchasing.send_claim")
def send_claim(nonconformity_id: str) -> bool:
    """Réclamation d'une non-conformité au fournisseur (copie à l'acheteur)."""
    from django.template.loader import render_to_string

    from apps.purchasing.models import NonConformity
    from apps.purchasing.services.orders import recipients

    nc = (
        NonConformity.objects.select_related(
            "purchase_order__organisation",
            "purchase_order__site",
            "purchase_order__buyer",
            "purchase_order__supplier",
            "receipt_line__receipt",
            "receipt_line__purchase_order_line__item",
        )
        .filter(pk=nonconformity_id)
        .first()
    )
    if nc is None or not recipients(nc.purchase_order):
        return False
    order = nc.purchase_order
    message = EmailMessage(
        subject=f"Réclamation {nc.code} — BC {order.code} — {order.organisation.name}",
        body=render_to_string("purchasing/claim_email.txt", {"nc": nc, "order": order}),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipients(order),
        cc=[order.buyer.email] if order.buyer.email else [],
    )
    message.send()
    return True


@shared_task(name="purchasing.daily_replenishment")
def daily_replenishment() -> int:
    """Méthode calendaire et juste-à-temps (lot 11.3), chaque jour à 06:00."""
    from apps.purchasing.services import auto_requests

    return auto_requests.daily()
