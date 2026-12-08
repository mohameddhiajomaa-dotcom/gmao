"""Tâches des analyses (lot 25.2, E80) : production des rapports, purge des rapports expirés."""

from celery import shared_task


@shared_task(name="analytics.generate_report")
def generate_report(export_id: str) -> str:
    from apps.analytics.services import report_exports
    from apps.core.models import ReportExport

    export = ReportExport.objects.select_related("user__organisation").filter(pk=export_id).first()
    if export is None:
        return "absent"
    return report_exports.run(export).status


@shared_task(name="analytics.purge_reports")
def purge_reports() -> int:
    from apps.analytics.services import report_exports

    return report_exports.purge()
