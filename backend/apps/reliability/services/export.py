"""Export Excel d'une AMDEC (lot 22.1, E77) : en-tête, lignes, couleurs des seuils de la grille."""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from apps.reliability.services import grid as grids

FILLS = {
    "OK": PatternFill("solid", fgColor="D1FAE5"),
    "WATCH": PatternFill("solid", fgColor="FEF3C7"),
    "CRITICAL": PatternFill("solid", fgColor="FECACA"),
}
COLUMNS = (
    ("N°", 6),
    ("Fonction", 28),
    ("Mode de défaillance", 28),
    ("Effet", 28),
    ("Cause", 28),
    ("Détection", 24),
    ("G", 5),
    ("F", 5),
    ("D", 5),
    ("C", 6),
    ("Action préconisée", 32),
    ("Responsable", 20),
    ("Échéance", 12),
    ("État", 12),
    ("Plan préventif", 18),
    ("G'", 5),
    ("F'", 5),
    ("D'", 5),
    ("C'", 6),
)


def fmea_xlsx(fmea) -> bytes:
    grid = grids.for_organisation(fmea.organisation)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "AMDEC"
    target = fmea.asset or fmea.asset_class
    sheet.append([f"{fmea.code} — révision {fmea.revision} — {fmea.get_status_display()}"])
    sheet["A1"].font = Font(bold=True, size=13)
    sheet.append([f"{fmea.title} · {target.code} {target.name}"])
    sheet.append(
        [
            f"Équipe : {fmea.team or '—'} · analysée le {fmea.analysed_on or '—'} · "
            f"seuil d'action {grid.acceptable_threshold}, seuil critique {grid.critical_threshold}"
        ]
    )
    sheet.append([])
    sheet.append([label for label, _width in COLUMNS])
    header = sheet.max_row
    for index, (_label, width) in enumerate(COLUMNS, start=1):
        cell = sheet.cell(row=header, column=index)
        cell.font = Font(bold=True)
        sheet.column_dimensions[cell.column_letter].width = width
    lines = fmea.lines.select_related("action_owner", "pm_plan").order_by("sequence")
    for line in lines:
        sheet.append(
            [
                line.sequence,
                line.function,
                line.failure_mode,
                line.effect,
                line.cause,
                line.detection_means,
                line.severity,
                line.occurrence,
                line.detection,
                line.criticality,
                line.recommended_action,
                line.action_owner.full_name if line.action_owner_id else "",
                line.action_due_on,
                line.get_action_status_display(),
                line.pm_plan.code if line.pm_plan_id else "",
                line.severity_after,
                line.occurrence_after,
                line.detection_after,
                line.criticality_after,
            ]
        )
        row = sheet.max_row
        for column, value in ((10, line.criticality), (19, line.criticality_after)):
            fill = FILLS.get(grids.band(grid, value))
            if fill is not None:
                sheet.cell(row=row, column=column).fill = fill
        for column in range(1, len(COLUMNS) + 1):
            sheet.cell(row=row, column=column).alignment = Alignment(wrap_text=True, vertical="top")
    sheet.freeze_panes = sheet.cell(row=header + 1, column=1)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
