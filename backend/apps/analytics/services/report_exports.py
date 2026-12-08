"""Exports de rapports (lot 25.2, E80) : demande (paramètres validés tout de suite, avec les
droits du demandeur), production en tâche de fond, notification, expiration après 7 jours."""

import logging
from datetime import timedelta

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.analytics.reports import catalogue
from apps.core.models import EventType, ReportExport, ReportFormat, ReportStatus
from apps.core.services.notifications import notify

logger = logging.getLogger(__name__)
KEEP_DAYS = 7


def request_export(user, code: str, *, file_format: str, params: dict) -> ReportExport:
    report = catalogue.REPORTS.get(code)
    if report is None:
        raise serializers.ValidationError({"report": [_("Rapport inconnu.")]})
    if file_format not in ReportFormat.values or file_format not in report.formats:
        raise serializers.ValidationError({"format": [_("Format indisponible pour ce rapport.")]})
    clean = catalogue.validate(report, user, params or {})
    export = ReportExport.objects.create(
        organisation_id=user.organisation_id,
        user=user,
        report_code=code,
        params=clean,
        file_format=file_format,
        created_by=user,
        updated_by=user,
    )
    from apps.analytics.tasks import generate_report

    transaction.on_commit(lambda: generate_report.delay(str(export.pk)))
    return export


def run(export: ReportExport) -> ReportExport:
    if export.status not in (ReportStatus.PENDING, ReportStatus.RUNNING):
        return export
    export.status = ReportStatus.RUNNING
    export.save(update_fields=["status", "updated_at"])
    report = catalogue.REPORTS[export.report_code]
    try:
        content, filename = catalogue.build(report, export.user, export.params, export.file_format)
    except Exception as error:  # noqa: BLE001 — tout échec est montré au demandeur
        logger.exception("Rapport %s en échec", export.pk)
        export.status = ReportStatus.FAILED
        export.error = str(error)[:2000] or error.__class__.__name__
        export.finished_at = timezone.now()
        export.save(update_fields=["status", "error", "finished_at", "updated_at"])
        notify(
            [export.user],
            EventType.REPORT_READY,
            title=_("Rapport en échec : %s") % report.title,
            body=export.error,
            link="/reports",
        )
        return export
    export.file.save(filename, ContentFile(content), save=False)
    export.filename = filename
    export.status = ReportStatus.DONE
    export.finished_at = timezone.now()
    export.expires_at = export.finished_at + timedelta(days=KEEP_DAYS)
    export.save()
    notify(
        [export.user],
        EventType.REPORT_READY,
        title=_("Rapport prêt : %s") % report.title,
        body=filename,
        link="/reports",
    )
    return export


def purge(now=None) -> int:
    now = now or timezone.now()
    count = 0
    for export in ReportExport.objects.filter(status=ReportStatus.DONE, expires_at__lte=now):
        if export.file:
            export.file.delete(save=False)
        export.file = ""
        export.status = ReportStatus.EXPIRED
        export.save(update_fields=["file", "status", "updated_at"])
        count += 1
    return count
