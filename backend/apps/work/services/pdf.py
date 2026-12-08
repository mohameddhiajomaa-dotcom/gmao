"""Bon de travail en PDF (SPEC 6) : en-tête, cible, tâches, sécurité, ressources, arrêt, clôture et
signature (ou zones de signature vides). Rendu par WeasyPrint, comme les étiquettes (lot 3.1)."""

import base64

from django.template.loader import render_to_string
from django.utils import timezone, translation
from weasyprint import HTML

from apps.work.models import LotoPhase
from apps.work.selectors import machine_of


def _signature_data_uri(work_order) -> str | None:
    document = work_order.signature_document
    if document is None or not document.file:
        return None
    with document.file.open("rb") as handle:
        content = handle.read()
    return "data:image/png;base64," + base64.b64encode(content).decode()


def _local(value):
    return timezone.localtime(value) if value else None


def work_order_html(work_order, *, language: str = "fr") -> str:
    machine = machine_of(work_order.asset)
    location = work_order.location or (machine.location if machine is not None else None)
    steps = list(work_order.loto_steps.order_by("phase", "sequence"))
    context = {
        "wo": work_order,
        "organisation": work_order.organisation,
        "machine": machine,
        "component": work_order.asset if machine and machine.pk != work_order.asset_id else None,
        "location": location,
        "status": work_order.status.label_for(language),
        "wo_type": work_order.wo_type.label_fr,
        "origin": work_order.work_requests.order_by("requested_at").first(),
        "tasks": list(work_order.tasks.select_related("unit").order_by("sequence")),
        "ppe": [row.label_fr for row in work_order.ppe.all()],
        "permits": list(work_order.permits.all()),
        "locks": [step for step in steps if step.phase == LotoPhase.LOCK],
        "unlocks": [step for step in steps if step.phase == LotoPhase.UNLOCK],
        "assignments": list(work_order.assignments.select_related("trade", "employee")),
        "time_entries": list(
            work_order.time_entries.filter(ended_at__isnull=False).select_related("employee")
        ),
        "parts": list(work_order.parts.select_related("item")),
        "tools": list(work_order.tools.select_related("tool")),
        "services": list(work_order.services.select_related("company")),
        "planned_start": _local(work_order.planned_start),
        "due_date": _local(work_order.due_date),
        "actual_start": _local(work_order.actual_start),
        "actual_end": _local(work_order.actual_end),
        "downtime_start": _local(work_order.downtime_start),
        "downtime_end": _local(work_order.downtime_end),
        "signed_at": _local(work_order.signed_at),
        "signature": _signature_data_uri(work_order),
        "printed_at": timezone.localtime(),
    }
    with translation.override(language):
        return render_to_string("work/work_order.html", context)


def work_order_pdf(work_order, *, language: str = "fr") -> bytes:
    return HTML(string=work_order_html(work_order, language=language)).write_pdf()
