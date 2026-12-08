"""Étiquettes des emplacements de rangement et des articles (SPEC 10.3) : même planche que les
machines (A4, 24 étiquettes, lot 3.1). Contenu des QR : `BIN:<magasin>:<emplacement>` et
`ITEM:<code>`, `SN:<code article>:<n° de série>` (unités sérialisées, lot 20.1), reconnus par
`/scan/`."""

from django.template.loader import render_to_string
from weasyprint import HTML

from apps.assets.services.labels import COLUMNS, LABELS_PER_PAGE, MAX_LABELS, _chunks, _qr

__all__ = [
    "MAX_LABELS",
    "bin_code",
    "bin_labels_pdf",
    "item_code",
    "item_labels_pdf",
    "unit_code",
    "unit_labels_pdf",
]


def bin_code(row) -> str:
    return f"BIN:{row.warehouse.code}:{row.code}"


def item_code(item) -> str:
    return f"ITEM:{item.code}"


def unit_code(unit) -> str:
    return f"SN:{unit.item.code}:{unit.serial_number}"


def _pdf(labels: list[dict]) -> bytes:
    pages = [_chunks(page, COLUMNS) for page in _chunks(labels, LABELS_PER_PAGE)]
    return (
        HTML(string=render_to_string("assets/labels.html", {"pages": pages})).render().write_pdf()
    )


def bin_labels_pdf(bins: list) -> bytes:
    return _pdf(
        [
            {
                "code": row.code,
                "name": row.warehouse.name,
                "place": f"{row.warehouse.site.code} · {row.warehouse.code}",
                "qr": _qr(bin_code(row)).svg_data_uri(border=1),
            }
            for row in bins
        ]
    )


def item_labels_pdf(items: list, warehouse=None) -> bytes:
    lines = {}
    if warehouse is not None:
        lines = {
            line.item_id: line
            for line in warehouse.stock_lines.filter(item__in=items).select_related("default_bin")
        }
    labels = []
    for item in items:
        line = lines.get(item.pk)
        place = warehouse.code if warehouse is not None else item.stock_unit.code
        if line is not None and line.default_bin is not None:
            place = f"{warehouse.code} · {line.default_bin.code}"
        labels.append(
            {
                "code": item.code,
                "name": item.name,
                "place": place,
                "qr": _qr(item_code(item)).svg_data_uri(border=1),
            }
        )
    return _pdf(labels)


def unit_labels_pdf(units: list) -> bytes:
    """Une étiquette par unité sérialisée : n° de série, article, QR `SN:…`."""
    return _pdf(
        [
            {
                "code": unit.serial_number,
                "name": unit.item.name,
                "place": unit.item.code,
                "qr": _qr(unit_code(unit)).svg_data_uri(border=1),
            }
            for unit in units
        ]
    )
