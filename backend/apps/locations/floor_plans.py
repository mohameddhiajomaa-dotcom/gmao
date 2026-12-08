"""Plans d'usine (lot 19.1, E72) : import (PNG, JPG, WebP, SVG contrôlé, PDF converti),
calibrage, versions, zones et points de sécurité. Coordonnées en mètres depuis le coin haut-gauche
de l'image ; `locations` ne dépend pas des machines (positions : `apps.assets.services.positions`).
"""

import io
import math
import re
import xml.etree.ElementTree as ET  # noqa: N817 — contenu contrôlé avant l'analyse (pas d'entité)
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models import DocumentKind
from apps.core.services import documents
from apps.locations.models import (
    AtexZone,
    FloorPlan,
    Location,
    LocationType,
    PlanStatus,
    PlanZone,
    SafetyPoint,
    ZoneType,
)

PLAN_LOCATION_TYPES = (LocationType.BUILDING, LocationType.FLOOR)
IMAGE_TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
SVG_MIME = "image/svg+xml"
PDF_DPI = 150
MAX_SIDE_PX = 8000  # au-delà, la page PDF est réduite (mémoire du navigateur)
MPP_STEP = Decimal("0.000001")
COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")

# SVG : rien d'exécutable ni d'externe (affiché dans le navigateur de tous les utilisateurs).
SVG_FORBIDDEN = (
    (re.compile(r"<\s*script", re.I), "script"),
    (re.compile(r"<!\s*(doctype|entity)", re.I), "entité"),
    (re.compile(r"foreignobject", re.I), "foreignObject"),
    (re.compile(r"\son[a-z]+\s*=", re.I), "événement"),
    (re.compile(r"javascript\s*:", re.I), "javascript"),
    (
        re.compile(r"(href|src)\s*=\s*[\"']\s*(https?:|//|data:(?!image/(png|jpe?g|webp)))", re.I),
        "lien externe",
    ),
    (re.compile(r"@import|url\(\s*[\"']?\s*(https?:|//)", re.I), "ressource externe"),
)
SVG_LENGTH = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*(px)?\s*$")


def _error(field: str, message: str) -> ValidationError:
    return ValidationError({field: [message]})


# Fichiers


def svg_size(content: bytes) -> tuple[int, int]:
    """Contrôle un SVG et renvoie ses dimensions en pixels (attributs `width`/`height`, sinon
    `viewBox`) ; `ValidationError` si le fichier contient un élément actif ou externe."""
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise _error("file", _("Le fichier SVG doit être encodé en UTF-8.")) from None
    for pattern, _label in SVG_FORBIDDEN:
        if pattern.search(text):
            raise _error(
                "file",
                _(
                    "Ce SVG contient un élément interdit (script, événement, lien ou ressource "
                    "externe) : exportez-le sans ces éléments ou utilisez une image PNG."
                ),
            )
    try:
        root = ET.fromstring(text)  # noqa: S314 — entités refusées ci-dessus
    except ET.ParseError:
        raise _error("file", _("Fichier SVG illisible.")) from None
    if not root.tag.lower().endswith("svg"):
        raise _error("file", _("Fichier SVG illisible."))
    width, height = root.get("width", ""), root.get("height", "")
    match_w, match_h = SVG_LENGTH.match(width), SVG_LENGTH.match(height)
    if match_w and match_h:
        size = (round(float(match_w.group(1))), round(float(match_h.group(1))))
    else:
        parts = re.split(r"[\s,]+", (root.get("viewBox") or "").strip())
        try:
            size = (round(float(parts[2])), round(float(parts[3])))
        except (IndexError, ValueError):
            raise _error(
                "file", _("Le SVG doit indiquer sa taille (width et height, ou viewBox).")
            ) from None
    if size[0] <= 0 or size[1] <= 0:
        raise _error("file", _("Le SVG doit indiquer sa taille (width et height, ou viewBox)."))
    return size


def _raster_size(upload) -> tuple[int, int]:
    from PIL import Image

    try:
        with Image.open(upload) as image:
            size = image.size
    except Exception:  # noqa: BLE001 — toute image illisible est refusée de la même façon
        raise _error("file", _("Image illisible.")) from None
    finally:
        upload.seek(0)
    return size


def _read_upload(upload) -> tuple[str, str, tuple[int, int] | None]:
    """`(type MIME, extension, dimensions)` ; dimensions `None` pour un PDF (convertie ensuite)."""
    name = (upload.name or "").lower()
    if name.endswith(".svg"):
        if upload.size > settings.DOCUMENT_MAX_SIZE:
            raise _error(
                "file",
                _("Fichier trop volumineux (%(max)s octets au maximum).")
                % {"max": settings.DOCUMENT_MAX_SIZE},
            )
        content = upload.read()
        upload.seek(0)
        return SVG_MIME, "svg", svg_size(content)
    try:
        mime, extension = documents.validate_upload(upload)
    except ValidationError as error:
        raise _error("file", error.messages[0]) from None
    if mime in IMAGE_TYPES:
        return mime, extension, _raster_size(upload)
    if mime == "application/pdf":
        return mime, extension, None
    raise _error("file", _("Format de plan non pris en charge : PNG, JPG, WebP, SVG ou PDF."))


def _attach(plan: FloorPlan, upload, mime: str, extension: str, user, *, label: str):
    return documents.attach(
        target=plan,
        upload=upload,
        kind=DocumentKind.FLOOR_PLAN,
        title=f"{plan.name} v{plan.version}{label}",
        user=user,
        validated=(mime, extension),
    )


def _set_image(plan: FloorPlan, document, size: tuple[int, int]) -> None:
    """Image affichée ; le calibrage reste valable si les dimensions n'ont pas changé."""
    if (plan.width_px, plan.height_px) != size:
        plan.meters_per_pixel = None
        plan.calibration = {}
    plan.image_document = document
    plan.width_px, plan.height_px = size
    plan.status = PlanStatus.READY
    plan.status_message = ""


def _store_file(plan: FloorPlan, upload, user) -> None:
    mime, extension, size = _read_upload(upload)
    if size is None:
        plan.source_document = _attach(plan, upload, mime, extension, user, label=" (PDF)")
        plan.status = PlanStatus.CONVERTING
        plan.status_message = ""
        plan.save()
        plan_id = str(plan.pk)

        def convert_later():
            from apps.locations.tasks import convert_floor_plan

            convert_floor_plan.delay(plan_id)

        transaction.on_commit(convert_later)
        return
    document = _attach(plan, upload, mime, extension, user, label="")
    plan.source_document = document
    _set_image(plan, document, size)
    plan.save()


@transaction.atomic
def create_floor_plan(*, location: Location, name: str, upload, user) -> FloorPlan:
    if location.location_type not in PLAN_LOCATION_TYPES:
        raise _error("location", _("Un plan se rattache à un bâtiment ou à un niveau."))
    if FloorPlan.objects.filter(location=location).exists():
        raise BusinessRuleError(
            _("Cet emplacement a déjà un plan : publiez une nouvelle version."),
            code="plan_exists",
        )
    name = (name or "").strip() or location.name
    plan = FloorPlan.objects.create(
        site_id=location.site_id,
        location=location,
        name=name[:150],
        created_by=user,
        updated_by=user,
    )
    _store_file(plan, upload, user)
    return plan


@transaction.atomic
def new_version(plan: FloorPlan, *, upload, user) -> FloorPlan:
    """Nouvelle image : les positions (en mètres) sont conservées ; le calibrage aussi si les
    dimensions sont identiques, sinon il est à refaire."""
    plan = FloorPlan.objects.select_for_update().get(pk=plan.pk)
    if plan.status == PlanStatus.CONVERTING:
        raise BusinessRuleError(
            _("La version précédente est encore en conversion."), code="plan_converting"
        )
    plan.version += 1
    plan.updated_by = user
    _store_file(plan, upload, user)
    return plan


def convert_pdf(plan_id) -> FloorPlan:
    """Convertit la première page du PDF d'origine en PNG (tâche `convert_floor_plan`)."""
    import pypdfium2 as pdfium

    plan = FloorPlan.objects.select_related("source_document").get(pk=plan_id)
    if plan.status != PlanStatus.CONVERTING or plan.source_document is None:
        return plan
    try:
        with plan.source_document.file.open("rb") as handle:
            pdf = pdfium.PdfDocument(handle.read())
        if len(pdf) == 0:
            raise ValueError("empty")
        page = pdf[0]
        width_pt, height_pt = page.get_size()
        scale = min(PDF_DPI / 72, MAX_SIDE_PX / max(width_pt, height_pt))
        image = page.render(scale=scale).to_pil()
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        size = image.size
        pdf.close()
    except Exception:  # noqa: BLE001 — PDF illisible : le plan passe en échec, sans planter
        plan.status = PlanStatus.FAILED
        plan.status_message = _("Le PDF n'a pas pu être converti en image.")
        plan.save(update_fields=["status", "status_message", "updated_at"])
        return plan
    upload = SimpleUploadedFile(f"plan-v{plan.version}.png", buffer.getvalue(), "image/png")
    with transaction.atomic():
        document = _attach(plan, upload, "image/png", "png", plan.updated_by, label="")
        _set_image(plan, document, size)
        plan.save()
    return plan


def _require_ready(plan: FloorPlan) -> None:
    if plan.status != PlanStatus.READY or plan.width_px is None:
        raise BusinessRuleError(_("Le plan n'est pas encore prêt."), code="plan_not_ready")


def require_calibrated(plan: FloorPlan) -> None:
    _require_ready(plan)
    if not plan.is_calibrated:
        raise BusinessRuleError(
            _("Calibrez d'abord le plan (deux points et leur distance réelle)."),
            code="plan_not_calibrated",
        )


def _point_px(plan: FloorPlan, value, field: str) -> tuple[float, float]:
    try:
        x, y = (float(value[0]), float(value[1]))
    except (TypeError, ValueError, IndexError):
        raise _error(field, _("Point invalide.")) from None
    if not (0 <= x <= plan.width_px and 0 <= y <= plan.height_px):
        raise _error(field, _("Le point doit être sur l'image du plan."))
    return x, y


@transaction.atomic
def calibrate(plan: FloorPlan, *, p1, p2, distance_m, user) -> FloorPlan:
    plan = FloorPlan.objects.select_for_update().get(pk=plan.pk)
    _require_ready(plan)
    a, b = _point_px(plan, p1, "p1"), _point_px(plan, p2, "p2")
    pixels = math.dist(a, b)
    if pixels < 10:
        raise _error("p2", _("Choisissez deux points éloignés d'au moins 10 pixels."))
    distance = Decimal(str(distance_m))
    if distance <= 0:
        raise _error("distance_m", _("La distance réelle doit être positive."))
    plan.meters_per_pixel = (distance / Decimal(str(pixels))).quantize(MPP_STEP, ROUND_HALF_UP)
    if plan.meters_per_pixel <= 0:
        raise _error("distance_m", _("Distance trop petite pour ce plan."))
    plan.calibration = {"p1": list(a), "p2": list(b), "distance_m": str(distance)}
    plan.updated_by = user
    plan.save()
    return plan


def check_inside(plan: FloorPlan, x_m, y_m, field: str = "x_m") -> None:
    """Coordonnées en mètres à l'intérieur de l'image calibrée."""
    require_calibrated(plan)
    x, y = Decimal(str(x_m)), Decimal(str(y_m))
    if not (0 <= x <= plan.width_m and 0 <= y <= plan.height_m):
        raise _error(field, _("La position doit être sur le plan."))


# Zones et points


def _polygon(plan: FloorPlan, polygon) -> list[list[float]]:
    if not isinstance(polygon, list) or len(polygon) < 3:
        raise _error("polygon", _("Une zone compte au moins trois points."))
    points = []
    for point in polygon:
        try:
            x, y = float(point[0]), float(point[1])
        except (TypeError, ValueError, IndexError):
            raise _error("polygon", _("Point invalide.")) from None
        check_inside(plan, x, y, "polygon")
        points.append([round(x, 3), round(y, 3)])
    return points


def save_zone(zone: PlanZone, *, user) -> PlanZone:
    plan = zone.floor_plan
    zone.polygon = _polygon(plan, zone.polygon)
    zone.name = (zone.name or "").strip()
    if not zone.name:
        raise _error("name", _("Indiquez le nom de la zone."))
    if zone.zone_type not in ZoneType.values:
        raise _error("zone_type", _("Type de zone inconnu."))
    if zone.zone_type == ZoneType.ATEX:
        if zone.atex_zone not in AtexZone.values:
            raise _error("atex_zone", _("Précisez la zone ATEX (0, 1, 2, 20, 21 ou 22)."))
    else:
        zone.atex_zone = ""
    if zone.location_id and zone.location.site_id != plan.site_id:
        raise _error("location", _("L'emplacement doit être sur le site du plan."))
    if zone.color and not COLOR.match(zone.color):
        raise _error("color", _("Couleur au format #RRGGBB."))
    if zone._state.adding:
        zone.created_by = user
    zone.updated_by = user
    zone.save()
    return zone


def save_safety_point(point: SafetyPoint, *, user) -> SafetyPoint:
    check_inside(point.floor_plan, point.x_m, point.y_m)
    point.code = (point.code or "").strip().upper()
    point.label = (point.label or "").strip()
    if not point.code:
        raise _error("code", _("Indiquez le code du point."))
    clash = SafetyPoint.objects.filter(
        floor_plan_id=point.floor_plan_id, code__iexact=point.code
    ).exclude(pk=point.pk)
    if clash.exists():
        raise _error("code", _("Ce code existe déjà sur ce plan."))
    if point._state.adding:
        point.created_by = user
    point.updated_by = user
    point.save()
    return point
