"""QR code d'une machine et planches d'étiquettes PDF (A4, 3 × 8 étiquettes de 70 × 37 mm)."""

import io

import segno
from django.conf import settings
from django.template.loader import render_to_string
from weasyprint import HTML

from apps.assets.models import Asset
from apps.assets.services.assets import effective_location

LABELS_PER_PAGE = 24
MAX_LABELS = 100
COLUMNS = 3


def sheet_url(asset: Asset) -> str:
    """Adresse de la fiche : l'appareil photo d'un téléphone l'ouvre directement."""
    return f"{settings.FRONTEND_URL}/assets/{asset.id}"


def _qr(text: str):
    return segno.make(text, error="m", micro=False)


def qr_svg(text: str) -> bytes:
    buffer = io.BytesIO()
    _qr(text).save(buffer, kind="svg", scale=4, border=2)
    return buffer.getvalue()


def _label(asset: Asset) -> dict:
    location = effective_location(asset)
    return {
        "code": asset.code,
        "name": asset.name,
        "place": " · ".join(
            part for part in (asset.site.code, location.code if location else "") if part
        ),
        "qr": _qr(sheet_url(asset)).svg_data_uri(border=1),
    }


def _chunks(items: list, size: int) -> list[list]:
    return [items[start : start + size] for start in range(0, len(items), size)]


def render_labels(assets: list[Asset]):
    """Document WeasyPrint mis en page (une page par tranche de 24 étiquettes)."""
    labels = [_label(asset) for asset in assets]
    pages = [_chunks(page, COLUMNS) for page in _chunks(labels, LABELS_PER_PAGE)]
    return HTML(string=render_to_string("assets/labels.html", {"pages": pages})).render()


def labels_pdf(assets: list[Asset]) -> bytes:
    return render_labels(assets).write_pdf()
