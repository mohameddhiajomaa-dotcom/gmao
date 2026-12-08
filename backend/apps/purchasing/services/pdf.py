"""Bon de commande en PDF (SPEC 11.6, lot 9) : rendu WeasyPrint, joint à l'e-mail d'envoi."""

from django.template.loader import render_to_string
from weasyprint import HTML


def purchase_order_html(order) -> str:
    lines = list(order.lines.select_related("item", "supplier_item").order_by("created_at"))
    return render_to_string(
        "purchasing/purchase_order.html",
        {
            "order": order,
            "organisation": order.organisation,
            "site": order.site,
            "supplier": order.supplier,
            "contact": order.supplier_contact,
            "lines": lines,
            "total_incl_tax": order.total_excl_tax + order.total_tax,
        },
    )


def purchase_order_pdf(order) -> bytes:
    return HTML(string=purchase_order_html(order)).write_pdf()


def rfq_html(row) -> str:
    """Demande de prix d'un fournisseur consulté : ni prix ni autres fournisseurs (lot 21)."""
    from apps.purchasing.models import SupplierItem
    from apps.purchasing.services.rfqs import recipients

    rfq = row.rfq
    lines = list(rfq.lines.select_related("item", "unit").order_by("position", "created_at"))
    references = dict(
        SupplierItem.objects.filter(
            supplier=row.supplier, item__in=[line.item_id for line in lines if line.item_id]
        ).values_list("item_id", "supplier_reference")
    )
    for line in lines:
        line.supplier_reference = references.get(line.item_id) or ""
    contact = row.contact or row.supplier.contacts.filter(is_primary=True).first()
    return render_to_string(
        "purchasing/rfq.html",
        {
            "rfq": rfq,
            "organisation": rfq.organisation,
            "site": rfq.site,
            "supplier": row.supplier,
            "contact": contact,
            "recipients": recipients(row),
            "lines": lines,
        },
    )


def rfq_pdf(row) -> bytes:
    return HTML(string=rfq_html(row)).write_pdf()
