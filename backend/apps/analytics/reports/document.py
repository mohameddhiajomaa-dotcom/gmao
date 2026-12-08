"""Document d'un rapport : chiffres clés et tableaux, rendus en PDF (WeasyPrint) ou en Excel
(une feuille de synthèse et une feuille par tableau, openpyxl)."""

import io
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from django.template.loader import render_to_string
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

EMPTY = "—"
BAR_MM = 30


@dataclass
class Column:
    title: str
    numeric: bool = False


@dataclass
class Section:
    title: str
    columns: list[Column]
    rows: list[list] = field(default_factory=list)
    note: str = ""
    bar_column: int | None = None  # colonne qui donne la longueur des barres (PDF)


@dataclass
class Document:
    title: str
    subtitle: str
    figures: list[tuple[str, str]] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    landscape: bool = False


def text(value) -> str:
    if value is None:
        return EMPTY
    if isinstance(value, Decimal):
        return f"{value:,.3f}".replace(",", " ").replace(".", ",")
    if isinstance(value, float):
        return f"{value:,.2f}".replace(",", " ").replace(".", ",")
    if isinstance(value, datetime):
        return timezone.localtime(value).strftime("%d/%m/%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    return str(value)


def _excel(value):
    if value is None:
        return EMPTY
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return timezone.localtime(value).replace(tzinfo=None)
    return value


def pdf_html(document: Document, *, organisation: str, user: str) -> str:
    sections = []
    for section in document.sections:
        peak = 0.0
        if section.bar_column is not None:
            peak = max((float(row[section.bar_column] or 0) for row in section.rows), default=0.0)
        rows = []
        for row in section.rows:
            cells = [
                {"text": text(value), "numeric": column.numeric}
                for value, column in zip(row, section.columns, strict=False)
            ]
            bar = 0.0
            if section.bar_column is not None and peak:
                bar = float(row[section.bar_column] or 0) / peak * BAR_MM
            # Texte au format CSS : un nombre serait écrit « 0,1 » par la localisation française.
            rows.append({"cells": cells, "bar": f"{bar:.1f}"})
        sections.append(
            {
                "title": section.title,
                "columns": section.columns,
                "rows": rows,
                "note": section.note,
                "bar_column": section.bar_column,
            }
        )
    return render_to_string(
        "reports/report.html",
        {
            "document": document,
            "sections": sections,
            "organisation": organisation,
            "user": user,
            "generated": timezone.localtime().strftime("%d/%m/%Y %H:%M"),
            "orientation": "landscape" if document.landscape else "portrait",
        },
    )


def to_pdf(document: Document, *, organisation: str, user: str) -> bytes:
    from weasyprint import HTML

    return HTML(string=pdf_html(document, organisation=organisation, user=user)).write_pdf()


def _sheet_title(title: str, used: set) -> str:
    base = "".join(ch for ch in title if ch not in "[]:*?/\\")[:31] or "Feuille"
    name, index = base, 2
    while name in used:
        suffix = f" ({index})"
        name, index = base[: 31 - len(suffix)] + suffix, index + 1
    used.add(name)
    return name


def to_xlsx(document: Document, *, organisation: str, user: str) -> bytes:
    workbook = Workbook()
    summary = workbook.active
    used: set = set()
    summary.title = _sheet_title("Synthèse", used)
    summary.append([document.title])
    summary["A1"].font = Font(bold=True, size=14)
    summary.append([f"{organisation} — {document.subtitle}"])
    summary.append([f"Produit le {timezone.localtime().strftime('%d/%m/%Y %H:%M')} pour {user}"])
    summary.append([])
    for label, value in document.figures:
        summary.append([label, value])
    summary.column_dimensions["A"].width = 42
    summary.column_dimensions["B"].width = 24
    header_fill = PatternFill("solid", fgColor="F2F2F2")
    for section in document.sections:
        sheet = workbook.create_sheet(_sheet_title(section.title, used))
        sheet.append([column.title for column in section.columns])
        for cell in sheet[1]:
            cell.font = Font(bold=True)
            cell.fill = header_fill
        for row in section.rows:
            sheet.append([_excel(value) for value in row[: len(section.columns)]])
        if section.note:
            sheet.append([])
            sheet.append([section.note])
        for index, column in enumerate(section.columns, start=1):
            sheet.column_dimensions[get_column_letter(index)].width = max(12, len(column.title) + 4)
        sheet.freeze_panes = "A2"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
