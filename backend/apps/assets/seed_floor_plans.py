"""Lot 19.1 (E72) : plans d'usine de démonstration, un par bâtiment (rez-de-chaussée de BAT-A,
BAT-B et BAT-C). Images dessinées par le jeu (Pillow, 1600 × 1000 px, 0,05 m par pixel, soit
80 m × 50 m), zones reprenant l'arbre des emplacements, points de sécurité (sectionneurs et vannes
reliés aux fiches sécurité des machines, extincteurs, douches, secours, point de rassemblement),
machines placées dans leur ligne ou leur atelier, magasins placés, quelques déplacements
historisés. Idempotent : un niveau qui a déjà un plan est laissé tel quel."""

import io
import math
from datetime import timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset, AssetPosition, AssetStatus, NodeType
from apps.core.models import Organisation, User
from apps.locations import floor_plans
from apps.locations.models import FloorPlan, Location, PlanZone, SafetyPoint

WIDTH_PX, HEIGHT_PX, MPP = 1600, 1000, Decimal("0.05")
PX = 20  # pixels par mètre
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
COLORS = {
    "WORKSHOP": "#2563eb",
    "LINE": "#0d9488",
    "DANGER": "#dc2626",
    "ATEX": "#f59e0b",
    "STORAGE": "#7c3aed",
    "OTHER": "#64748b",
}

# Niveau du plan : (site, code du niveau, nom du plan, zones, points, magasins).
# Zone : (nom, type, zone ATEX, code d'emplacement, rectangle x1, y1, x2, y2 en mètres).
# Les machines se placent dans le rectangle de la zone de leur emplacement (ou d'un ancêtre).
# Point : (code, libellé, type, énergie, x, y). Magasin : (code, x, y).
PLANS = (
    (
        "SFX",
        "A-N0",
        "Bâtiment A — Rez-de-chaussée",
        (
            ("Atelier emboutissage", "WORKSHOP", "", "A-EMB", (4, 4, 56, 44)),
            ("Ligne E1 — Presses lourdes", "LINE", "", "A-E1", (7, 7, 53, 21)),
            ("Zone de pressage", "DANGER", "", None, (9, 9, 51, 19)),
            ("Ligne E2 — Presses légères", "LINE", "", "A-E2", (7, 27, 53, 41)),
            ("Local utilités", "WORKSHOP", "", "A-UTL", (60, 4, 76, 24)),
        ),
        (
            ("Q1-A12", "Sectionneur Q1 armoire A12", "ELECTRICAL_ISOLATOR", "ELECTRICAL", 10, 23),
            ("Q1-A14", "Sectionneur Q1 armoire A14", "ELECTRICAL_ISOLATOR", "ELECTRICAL", 26, 23),
            ("Q2-A11", "Sectionneur Q2 armoire A11", "ELECTRICAL_ISOLATOR", "ELECTRICAL", 42, 23),
            ("V3", "Vanne V3 + purge accumulateur", "VALVE", "HYDRAULIC", 14, 23.5),
            ("V1", "Vanne V1 + purge accumulateur", "VALVE", "HYDRAULIC", 30, 23.5),
            ("VG-6B", "Vanne générale air 6 bar", "VALVE", "PNEUMATIC", 58, 14),
            ("TGBT-A", "Tableau général basse tension", "ELECTRICAL_CABINET", "ELECTRICAL", 72, 27),
            ("EXT-A1", "Extincteur CO2", "FIRE_EXTINGUISHER", "", 5, 24),
            ("EXT-A2", "Extincteur poudre", "FIRE_EXTINGUISHER", "", 55, 24),
            ("EXT-A3", "Extincteur CO2", "FIRE_EXTINGUISHER", "", 68, 25),
            ("DS-A1", "Douche de sécurité", "EMERGENCY_SHOWER", "", 59, 40),
            ("SEC-A", "Armoire de secours", "FIRST_AID", "", 59, 44),
            ("RASS-A", "Point de rassemblement", "ASSEMBLY_POINT", "", 77, 47),
        ),
        (("MAG-SFX", 68, 36),),
    ),
    (
        "SFX",
        "B-N0",
        "Bâtiment B — Rez-de-chaussée",
        (
            ("Atelier soudure", "WORKSHOP", "", "B-SOU", (4, 4, 46, 46)),
            ("Ligne S1 — Soudure longerons", "LINE", "", "B-S1", (7, 7, 43, 20)),
            ("Ligne S2 — Soudure traverses", "LINE", "", "B-S2", (7, 25, 43, 43)),
            ("Atelier usinage", "WORKSHOP", "", "B-USI", (50, 4, 77, 46)),
            ("Îlot U1", "LINE", "", "B-U1", (53, 8, 74, 42)),
        ),
        (
            ("Q-R03", "Sectionneur robot, armoire R03", "ELECTRICAL_ISOLATOR", "ELECTRICAL", 9, 22),
            ("V-PINCE", "Vanne pince 6 bar", "VALVE", "PNEUMATIC", 13, 22),
            (
                "Q-CU01",
                "Interrupteur général du centre",
                "ELECTRICAL_ISOLATOR",
                "ELECTRICAL",
                52,
                44,
            ),
            ("V-BROCHE", "Vanne d'air de la broche", "VALVE", "PNEUMATIC", 56, 44),
            ("EXT-B1", "Extincteur CO2", "FIRE_EXTINGUISHER", "", 5, 23),
            ("EXT-B2", "Extincteur poudre", "FIRE_EXTINGUISHER", "", 48, 23),
            ("DS-B1", "Douche oculaire", "EMERGENCY_SHOWER", "", 48, 44),
            ("SEC-B", "Armoire de secours", "FIRST_AID", "", 48, 5),
            ("RASS-B", "Point de rassemblement", "ASSEMBLY_POINT", "", 78, 48),
        ),
        (("MAG-SFX-ELE", 62, 45),),
    ),
    (
        "SOU",
        "C-N0",
        "Bâtiment C — Rez-de-chaussée",
        (
            ("Traitement thermique", "WORKSHOP", "", "C-TTH", (4, 4, 30, 22)),
            ("Peinture (ATEX zone 2)", "ATEX", "2", "C-PEI", (34, 4, 56, 22)),
            ("Assemblage", "WORKSHOP", "", "C-ASM", (4, 26, 62, 46)),
            ("Ligne A1 — Assemblage berceaux", "LINE", "", "C-A1", (7, 29, 59, 43)),
            ("Utilités", "WORKSHOP", "", "C-UTL", (60, 4, 77, 22)),
        ),
        (
            (
                "Q-F02",
                "Sectionneur four, armoire F02",
                "ELECTRICAL_ISOLATOR",
                "ELECTRICAL",
                6,
                23.5,
            ),
            ("V-GAZ", "Vanne gaz du brûleur", "VALVE", "THERMAL", 12, 23.5),
            (
                "DJ-RES",
                "Disjoncteur des résistances",
                "ELECTRICAL_ISOLATOR",
                "ELECTRICAL",
                18,
                23.5,
            ),
            ("EXT-C1", "Extincteur CO2", "FIRE_EXTINGUISHER", "", 32, 10),
            ("EXT-C2", "Extincteur mousse", "FIRE_EXTINGUISHER", "", 58, 12),
            ("EXT-C3", "Extincteur poudre", "FIRE_EXTINGUISHER", "", 64, 24),
            ("DS-C1", "Douche de sécurité", "EMERGENCY_SHOWER", "", 58, 4),
            ("SEC-C", "Armoire de secours", "FIRST_AID", "", 66, 45),
            ("RASS-C", "Point de rassemblement", "ASSEMBLY_POINT", "", 77, 47),
        ),
        (("MAG-SOU", 70, 36),),
    ),
)

# Points de consignation des fiches sécurité (bloc 3.1) → point du plan.
ISOLATION_LINKS = {
    ("PR-400", "Sectionneur Q1 armoire A12"): "Q1-A12",
    ("PR-400", "Vanne V3 + purge accumulateur"): "V3",
    ("PR-400", "Vanne générale 6 bar"): "VG-6B",
    ("PR-630", "Sectionneur Q1 armoire A14"): "Q1-A14",
    ("PR-630", "Vanne V1 + purge accumulateur"): "V1",
    ("PR-250", "Sectionneur Q2 armoire A11"): "Q2-A11",
    ("PR-250", "Vanne générale 6 bar"): "VG-6B",
    ("RS-03", "Sectionneur robot, armoire R03"): "Q-R03",
    ("RS-03", "Vanne pince 6 bar"): "V-PINCE",
    ("CU-01", "Interrupteur général du centre"): "Q-CU01",
    ("CU-01", "Vanne d'air de la broche"): "V-BROCHE",
    ("FO-02", "Sectionneur four, armoire F02"): "Q-F02",
    ("FO-02", "Vanne gaz du brûleur"): "V-GAZ",
    ("FO-02", "Disjoncteur des résistances"): "DJ-RES",
}

# Déplacements historisés sur le plan (règle 6) : machine, ancienne position (x, y), il y a
# combien de jours, motif du déplacement vers la position actuelle.
MOVES = (
    ("PM-160", (20, 34), 240, "Réimplantation de la ligne E2"),
    ("RS-07", (12, 30), 150, "Rééquilibrage de la ligne S2"),
    ("CV-11", (12, 32), 90, "Allongement du convoyeur"),
)


def _rect(box) -> list[list[float]]:
    x1, y1, x2, y2 = box
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


def _draw(name: str, zones, points) -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype(FONT, 22)
        small = ImageFont.truetype(FONT, 16)
        title = ImageFont.truetype(FONT, 30)
    except OSError:  # police absente hors de l'image Docker
        font = small = title = ImageFont.load_default()
    image = Image.new("RGB", (WIDTH_PX, HEIGHT_PX), "#f8fafc")
    draw = ImageDraw.Draw(image, "RGBA")
    for metre in range(0, 81, 5):  # quadrillage de 5 m
        draw.line([(metre * PX, 0), (metre * PX, HEIGHT_PX)], fill="#e2e8f0", width=1)
    for metre in range(0, 51, 5):
        draw.line([(0, metre * PX), (WIDTH_PX, metre * PX)], fill="#e2e8f0", width=1)
    draw.rectangle([2 * PX, 2 * PX, 78 * PX, 48 * PX], outline="#334155", width=8)  # murs
    draw.rectangle([36 * PX, 47 * PX, 44 * PX, 49 * PX], fill="#f8fafc")  # porte
    for zone_name, zone_type, _atex, _location, (x1, y1, x2, y2) in zones:
        if zone_type in ("DANGER", "ATEX"):
            continue  # zones de sécurité : dessinées par l'application, pas sur le fond
        draw.rectangle([x1 * PX, y1 * PX, x2 * PX, y2 * PX], outline="#94a3b8", width=3)
        draw.text((x1 * PX + 10, y1 * PX + 6), zone_name, fill="#475569", font=font)
    for code, _label, point_type, _energy, x, y in points:
        if point_type == "ELECTRICAL_CABINET":
            draw.rectangle([x * PX - 18, y * PX - 12, x * PX + 18, y * PX + 12], fill="#cbd5e1")
            draw.text((x * PX - 26, y * PX + 16), code, fill="#475569", font=small)
    draw.text((3 * PX, 0.4 * PX), name, fill="#0f172a", font=title)
    draw.text((62 * PX, 49 * PX), "Échelle : 1 carreau = 5 m", fill="#64748b", font=small)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def _zone_for(location: Location, rects: dict) -> tuple | None:
    """Rectangle de la zone de l'emplacement, ou du plus proche ancêtre qui en a une."""
    if location.pk in rects:
        return rects[location.pk]
    for ancestor in reversed(location.ancestor_ids):
        if ancestor in rects:
            return rects[ancestor]
    return None


def _grid(box, count: int) -> list[tuple[Decimal, Decimal, Decimal, Decimal]]:
    """`count` positions régulières dans un rectangle (x, y, largeur, profondeur en mètres)."""
    x1, y1, x2, y2 = box
    width, height = x2 - x1, y2 - y1
    columns = max(1, math.ceil(math.sqrt(count * width / height)))
    rows = max(1, math.ceil(count / columns))
    cell_w, cell_h = width / columns, height / rows
    cells = []
    for index in range(count):
        row, column = divmod(index, columns)
        x = x1 + cell_w * (column + 0.5)
        y = y1 + cell_h * (row + 0.5)
        cells.append(
            (
                Decimal(f"{x:.3f}"),
                Decimal(f"{y:.3f}"),
                Decimal(f"{min(cell_w * 0.55, 6):.2f}"),
                Decimal(f"{min(cell_h * 0.5, 4):.2f}"),
            )
        )
    return cells


def _place_machines(plan: FloorPlan, rects: dict, user) -> int:
    machines = (
        Asset.objects.filter(
            site_id=plan.site_id,
            node_type=NodeType.MACHINE,
            location__path__startswith=plan.location.path,
        )
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .select_related("location")
        .order_by("location__path", "code")
    )
    groups: dict[tuple, list[Asset]] = {}
    for machine in machines:
        box = _zone_for(machine.location, rects)
        if box is not None:
            groups.setdefault(box, []).append(machine)
    now = timezone.now()
    placed = 0
    for box, rows in groups.items():
        for machine, (x, y, width, depth) in zip(rows, _grid(box, len(rows)), strict=True):
            AssetPosition.objects.create(
                asset=machine,
                floor_plan=plan,
                x_m=x,
                y_m=y,
                width_m=width,
                depth_m=depth,
                valid_from=now - timedelta(days=400),
                moved_by=user,
                reason="Implantation initiale",
                created_by=user,
                updated_by=user,
            )
            placed += 1
    return placed


def _history(org, user) -> None:
    for code, (x, y), days, reason in MOVES:
        current = (
            AssetPosition.objects.filter(
                asset__site__organisation=org, asset__code=code, valid_to__isnull=True
            )
            .select_related("asset")
            .first()
        )
        if current is None or current.asset.positions.count() > 1:
            continue
        moved_at = timezone.now() - timedelta(days=days)
        AssetPosition.objects.create(
            asset=current.asset,
            floor_plan=current.floor_plan,
            x_m=Decimal(x),
            y_m=Decimal(y),
            width_m=current.width_m,
            depth_m=current.depth_m,
            valid_from=current.valid_from,
            valid_to=moved_at,
            moved_by=user,
            reason="Implantation initiale",
            created_by=user,
            updated_by=user,
        )
        current.valid_from = moved_at
        current.reason = reason
        current.save(update_fields=["valid_from", "reason"])


def _link_isolations(org) -> None:
    """Relie les points de consignation des fiches sécurité aux points du plan, et les étapes
    LOTO des OT encore ouverts de ces machines."""
    from apps.work.models import OPEN_STATES, LotoStep, MachineIsolationPoint

    points = {
        point.code: point
        for point in SafetyPoint.objects.filter(floor_plan__site__organisation=org)
    }
    for (machine_code, label), point_code in ISOLATION_LINKS.items():
        point = points.get(point_code)
        if point is None:
            continue
        MachineIsolationPoint.objects.filter(
            profile__asset__site__organisation=org,
            profile__asset__code=machine_code,
            isolation_point=label,
            safety_point__isnull=True,
        ).update(safety_point=point)
        LotoStep.objects.filter(
            work_order__organisation=org,
            work_order__asset__code=machine_code,
            work_order__base_state__in=OPEN_STATES,
            isolation_point=label,
            safety_point__isnull=True,
        ).update(safety_point=point)


@transaction.atomic
def seed_floor_plans(org: Organisation) -> str:
    from apps.inventory.models import Warehouse

    user = User.objects.filter(organisation=org, email="methodes@demo.gmao").first()
    for site_code, level_code, name, zones, points, warehouses in PLANS:
        level = Location.objects.filter(
            site__organisation=org, site__code=site_code, code=level_code
        ).first()
        if level is None or FloorPlan.objects.filter(location=level).exists():
            continue
        image = SimpleUploadedFile(
            f"{level_code.lower()}.png", _draw(name, zones, points), "image/png"
        )
        plan = floor_plans.create_floor_plan(location=level, name=name, upload=image, user=user)
        plan = floor_plans.calibrate(
            plan, p1=[0, 0], p2=[1000, 0], distance_m=Decimal("50"), user=user
        )
        locations = {row.code: row for row in Location.objects.filter(site_id=plan.site_id)}
        rects = {}
        for zone_name, zone_type, atex, location_code, box in zones:
            location = locations.get(location_code) if location_code else None
            PlanZone.objects.create(
                floor_plan=plan,
                location=location,
                name=zone_name,
                zone_type=zone_type,
                atex_zone=atex,
                polygon=_rect(box),
                color=COLORS[zone_type],
                created_by=user,
                updated_by=user,
            )
            if location is not None:
                rects[location.pk] = box
        SafetyPoint.objects.bulk_create(
            SafetyPoint(
                floor_plan=plan,
                code=code,
                label=label,
                point_type=point_type,
                energy_type=energy,
                x_m=Decimal(str(x)),
                y_m=Decimal(str(y)),
                created_by=user,
                updated_by=user,
            )
            for code, label, point_type, energy, x, y in points
        )
        _place_machines(plan, rects, user)
        for code, x, y in warehouses:
            Warehouse.objects.filter(site_id=plan.site_id, code=code).update(
                floor_plan=plan, x_m=Decimal(x), y_m=Decimal(y)
            )
    _history(org, user)
    _link_isolations(org)
    count = FloorPlan.objects.filter(site__organisation=org).count()
    placed = AssetPosition.objects.filter(
        floor_plan__site__organisation=org, valid_to__isnull=True
    ).count()
    return f"plans d'usine : {count} plans, {placed} machines placées"
