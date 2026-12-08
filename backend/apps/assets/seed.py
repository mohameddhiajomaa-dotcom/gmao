"""Jeu de démonstration : familles, types de composants et 39 machines avec leurs composants.

Équipementier automobile (00-synthese, Q3) : presses d'emboutissage, robots de soudure, centres
d'usinage, fours, convoyeurs, compresseurs, cabines de peinture. Idempotent : les codes servent
de clés, une machine existante n'est jamais recréée.
"""

from datetime import date
from decimal import Decimal

from django.db import transaction

from apps.assets.models import Asset, AssetClass, AssetSupplier, MachineTemplate
from apps.assets.services import assets, classes, criticality, movements, status, templates
from apps.core.models import Company, Organisation, Site, User
from apps.locations.models import Location

# (code, nom, code parent, attributs [(code, libellé, type, obligatoire, choix)])
FAMILIES = (
    (
        "PRS",
        "Presse",
        None,
        [
            ("force_t", "Force nominale (t)", "NUMBER", True, []),
            ("table_mm", "Dimensions de table (mm)", "TEXT", False, []),
        ],
    ),
    ("PRS-H", "Presse hydraulique", "PRS", []),
    (
        "PRS-M",
        "Presse mécanique",
        "PRS",
        [
            ("strokes_per_min", "Coups par minute", "NUMBER", False, []),
        ],
    ),
    (
        "ROB",
        "Robot de soudure",
        None,
        [
            ("axes", "Nombre d'axes", "NUMBER", False, []),
            ("payload_kg", "Charge utile (kg)", "NUMBER", False, []),
            ("reach_mm", "Portée (mm)", "NUMBER", False, []),
            ("process", "Procédé", "CHOICE", False, ["MIG/MAG", "Point", "Laser"]),
        ],
    ),
    (
        "CNC",
        "Centre d'usinage",
        None,
        [
            ("axes", "Nombre d'axes", "NUMBER", False, []),
            ("spindle", "Cône de broche", "CHOICE", False, ["SK40", "HSK63", "BT40"]),
            ("travel_x_mm", "Course X (mm)", "NUMBER", False, []),
        ],
    ),
    (
        "FOU",
        "Four",
        None,
        [
            ("max_temp_c", "Température maximale (°C)", "NUMBER", True, []),
            ("heating", "Chauffage", "CHOICE", False, ["Gaz", "Électrique"]),
        ],
    ),
    (
        "CNV",
        "Convoyeur",
        None,
        [
            ("length_m", "Longueur (m)", "NUMBER", False, []),
            (
                "conveyor_type",
                "Type de convoyeur",
                "CHOICE",
                False,
                ["Bande", "Rouleaux", "Chaîne"],
            ),
        ],
    ),
    (
        "CMP",
        "Compresseur",
        None,
        [
            ("flow_m3_min", "Débit (m³/min)", "NUMBER", False, []),
            ("pressure_bar", "Pression (bar)", "NUMBER", False, []),
            ("compressor_type", "Technologie", "CHOICE", False, ["Vis", "Piston"]),
        ],
    ),
    (
        "PNT",
        "Cabine de peinture",
        None,
        [
            ("booth_type", "Type de cabine", "CHOICE", False, ["Poudre", "Liquide"]),
        ],
    ),
)

# (code, nom, durée de vie par défaut, unité) ; les trois premiers servent aux sous-ensembles.
COMPONENT_TYPES = (
    ("GRH", "Groupe hydraulique", None, ""),
    ("GRM", "Groupe moteur", None, ""),
    ("ARM", "Armoire électrique", None, ""),
    ("MOT", "Moteur électrique", 40000, "HOURS"),
    ("RED", "Réducteur", 30000, "HOURS"),
    ("ROU", "Roulement", 20000, "HOURS"),
    ("POM", "Pompe hydraulique", 15000, "HOURS"),
    ("VER", "Vérin", 5000000, "CYCLES"),
    ("VAR", "Variateur de vitesse", 60000, "HOURS"),
    ("API", "Automate programmable", None, ""),
    ("TOR", "Torche de soudage", 500000, "CYCLES"),
    ("BRU", "Brûleur", 20000, "HOURS"),
)

# Arbre de chaque famille : (suffixe, désignation, nature, type, suffixe du parent).
SUB, COMP = "SUB_ASSEMBLY", "COMPONENT"
ARMOIRE = ("-AR01", "Armoire électrique", SUB, "ARM", None)
STRUCTURES = {
    "PRS-H": (
        ("-GH01", "Groupe hydraulique", SUB, "GRH", None),
        ("-GH01-PO1", "Pompe principale", COMP, "POM", "-GH01"),
        ("-GH01-M1", "Moteur de pompe", COMP, "MOT", "-GH01"),
        ("-GH01-VE1", "Vérin principal", COMP, "VER", "-GH01"),
        ARMOIRE,
        ("-AR01-AP1", "Automate", COMP, "API", "-AR01"),
    ),
    "PRS-M": (
        ("-GM01", "Groupe moteur", SUB, "GRM", None),
        ("-GM01-M1", "Moteur principal", COMP, "MOT", "-GM01"),
        ("-GM01-RD1", "Réducteur du volant", COMP, "RED", "-GM01"),
        ("-GM01-RO1", "Roulements du volant", COMP, "ROU", "-GM01"),
        ARMOIRE,
        ("-AR01-AP1", "Automate", COMP, "API", "-AR01"),
        ("-AR01-VA1", "Variateur", COMP, "VAR", "-AR01"),
    ),
    "ROB": (
        ("-M1", "Moteur axe 1", COMP, "MOT", None),
        ("-M2", "Moteur axe 2", COMP, "MOT", None),
        ("-M3", "Moteur axe 3", COMP, "MOT", None),
        ("-RD1", "Réducteur axe 1", COMP, "RED", None),
        ("-TO1", "Torche de soudage", COMP, "TOR", None),
        ("-AR01", "Contrôleur", SUB, "ARM", None),
        ("-AR01-VA1", "Variateurs d'axes", COMP, "VAR", "-AR01"),
    ),
    "CNC": (
        ("-GM01", "Broche", SUB, "GRM", None),
        ("-GM01-M1", "Moteur de broche", COMP, "MOT", "-GM01"),
        ("-GM01-RO1", "Roulements de broche", COMP, "ROU", "-GM01"),
        ARMOIRE,
        ("-AR01-AP1", "Commande numérique", COMP, "API", "-AR01"),
        ("-AR01-VA1", "Variateur de broche", COMP, "VAR", "-AR01"),
    ),
    "FOU": (
        ("-BR1", "Brûleur 1", COMP, "BRU", None),
        ("-BR2", "Brûleur 2", COMP, "BRU", None),
        ("-M1", "Moteur de recirculation", COMP, "MOT", None),
        ARMOIRE,
        ("-AR01-AP1", "Automate", COMP, "API", "-AR01"),
    ),
    "CNV": (
        ("-M1", "Moteur d'entraînement", COMP, "MOT", None),
        ("-RD1", "Réducteur", COMP, "RED", None),
        ("-RO1", "Roulements", COMP, "ROU", None),
    ),
    "CMP": (
        ("-M1", "Moteur", COMP, "MOT", None),
        ("-RO1", "Roulements", COMP, "ROU", None),
        ARMOIRE,
        ("-AR01-VA1", "Variateur", COMP, "VAR", "-AR01"),
    ),
    "PNT": (
        ("-M1", "Moteur d'extraction", COMP, "MOT", None),
        ARMOIRE,
        ("-AR01-AP1", "Automate", COMP, "API", "-AR01"),
    ),
}

# Caractéristiques communes d'une famille : tension (V), puissance (kW), air (bar), eau,
# postes/jour, heures/an, cadence (pièces/h), coût d'arrêt (TND/h), coût d'acquisition (TND).
FAMILY_DEFAULTS = {
    "PRS-H": (400, "90", "6", True, 2, 4400, "600", "850", "1200000"),
    "PRS-M": (400, "45", "6", False, 2, 4400, "1500", "350", "450000"),
    "ROB": (400, "12", "6", False, 3, 6000, None, "250", "180000"),
    "CNC": (400, "25", "6", True, 2, 4400, "40", "180", "320000"),
    "FOU": (400, "60", None, True, 3, 7000, "200", "700", "650000"),
    "CNV": (400, "5.5", None, False, 2, 4400, None, "120", "60000"),
    "CMP": (400, "75", None, False, 3, 7500, None, "400", "85000"),
    "PNT": (400, "30", "6", False, 2, 4400, "120", "300", "240000"),
}

# Notes de criticité (sécurité, production, qualité, environnement, coût) par famille :
# presses et fours en A, robots, centres d'usinage et compresseurs en B, le reste en C.
SCORES = {
    "PRS-H": (4, 4, 3, 2, 3),
    "PRS-M": (4, 4, 3, 2, 3),
    "FOU": (4, 4, 3, 3, 3),
    "ROB": (2, 3, 3, 1, 2),
    "CNC": (2, 3, 3, 1, 3),
    "CMP": (2, 3, 1, 2, 3),
    "CNV": (1, 2, 1, 1, 2),
    "PNT": (2, 1, 2, 2, 1),
}
CRITERIA = ("safety", "production", "quality", "environment", "cost")


def _machines() -> list[tuple]:
    """(site, code, désignation, famille, emplacement, constructeur, année, attributs)."""
    rows = [
        (
            "SFX",
            "PR-400",
            "Presse hydraulique 400 t",
            "PRS-H",
            "A-E1-P1",
            "Schuler Pressen GmbH",
            2018,
            {"force_t": 400, "table_mm": "2500 × 1600"},
        ),
        (
            "SFX",
            "PR-630",
            "Presse hydraulique 630 t",
            "PRS-H",
            "A-E1-P2",
            "Schuler Pressen GmbH",
            2020,
            {"force_t": 630, "table_mm": "3000 × 1800"},
        ),
        (
            "SFX",
            "PR-250",
            "Presse hydraulique 250 t",
            "PRS-H",
            "A-E1-P3",
            "Schuler Pressen GmbH",
            2015,
            {"force_t": 250, "table_mm": "2000 × 1200"},
        ),
        (
            "SFX",
            "PM-160",
            "Presse mécanique 160 t",
            "PRS-M",
            "A-E2",
            None,
            2012,
            {"force_t": 160, "strokes_per_min": 40},
        ),
        (
            "SFX",
            "PM-110",
            "Presse mécanique 110 t",
            "PRS-M",
            "A-E2",
            None,
            2019,
            {"force_t": 110, "strokes_per_min": 60},
        ),
        (
            "SFX",
            "PM-80",
            "Presse mécanique 80 t",
            "PRS-M",
            "A-E2",
            None,
            2008,
            {"force_t": 80, "strokes_per_min": 70},
        ),
    ]
    for number in range(1, 9):
        kuka = number <= 5
        rows.append(
            (
                "SFX",
                f"RS-{number:02}",
                f"Robot de soudure {number:02}",
                "ROB",
                "B-S1" if number <= 4 else "B-S2",
                "KUKA Deutschland GmbH" if kuka else "Fanuc Europe",
                2016 + number,
                {
                    "axes": 6,
                    "payload_kg": 16 if kuka else 12,
                    "reach_mm": 1610 if kuka else 1440,
                    "process": "MIG/MAG" if number <= 4 else "Point",
                },
            )
        )
    for number in range(1, 6):
        rows.append(
            (
                "SFX",
                f"CU-{number:02}",
                f"Centre d'usinage {number:02}",
                "CNC",
                "B-U1",
                None,
                2013 + 2 * number,
                {"axes": 5 if number >= 4 else 3, "spindle": "HSK63", "travel_x_mm": 800},
            )
        )
    rows += [
        (
            "SFX",
            "CV-01",
            "Convoyeur de la ligne E1",
            "CNV",
            "A-E1",
            None,
            2016,
            {"length_m": 24, "conveyor_type": "Rouleaux"},
        ),
        # Déplacé vers B-S1 par le jeu de démonstration (mouvement historisé).
        (
            "SFX",
            "CV-02",
            "Convoyeur mobile",
            "CNV",
            "A-E2",
            None,
            2017,
            {"length_m": 12, "conveyor_type": "Bande"},
        ),
        (
            "SFX",
            "CP-01",
            "Compresseur à vis 1",
            "CMP",
            "A-UTL",
            "Atlas Copco",
            2019,
            {"flow_m3_min": 12.5, "pressure_bar": 8, "compressor_type": "Vis"},
        ),
        (
            "SFX",
            "CP-02",
            "Compresseur à vis 2",
            "CMP",
            "A-UTL",
            "Atlas Copco",
            2021,
            {"flow_m3_min": 12.5, "pressure_bar": 8, "compressor_type": "Vis"},
        ),
    ]
    for number in range(1, 4):
        rows.append(
            (
                "SOU",
                f"FO-{number:02}",
                f"Four de traitement thermique {number:02}",
                "FOU",
                "C-TTH",
                None,
                2012 + 3 * number,
                {"max_temp_c": 950, "heating": "Gaz"},
            )
        )
    rows += [
        (
            "SOU",
            "CB-01",
            "Cabine de peinture poudre",
            "PNT",
            "C-PEI",
            None,
            2018,
            {"booth_type": "Poudre"},
        ),
        (
            "SOU",
            "CB-02",
            "Cabine de peinture liquide",
            "PNT",
            "C-PEI",
            None,
            2021,
            {"booth_type": "Liquide"},
        ),
    ]
    for number in range(11, 17):
        rows.append(
            (
                "SOU",
                f"RS-{number}",
                f"Robot de soudure {number}",
                "ROB",
                "C-A1",
                "KUKA Deutschland GmbH",
                2015 + number % 6,
                {"axes": 6, "payload_kg": 8, "reach_mm": 1420, "process": "Point"},
            )
        )
    for number in range(11, 14):
        rows.append(
            (
                "SOU",
                f"CV-{number}",
                f"Convoyeur à chaîne {number}",
                "CNV",
                "C-A1",
                None,
                2016,
                {"length_m": 18, "conveyor_type": "Chaîne"},
            )
        )
    rows += [
        (
            "SOU",
            "CP-11",
            "Compresseur à vis 11",
            "CMP",
            "C-UTL",
            "Atlas Copco",
            2017,
            {"flow_m3_min": 9.8, "pressure_bar": 8, "compressor_type": "Vis"},
        ),
        (
            "SOU",
            "CP-12",
            "Compresseur à piston 12",
            "CMP",
            "C-UTL",
            "Atlas Copco",
            2011,
            {"flow_m3_min": 4.2, "pressure_bar": 10, "compressor_type": "Piston"},
        ),
    ]
    return rows


# (code, statut, motif) ; appliqués une seule fois.
STATUSES = (
    ("PR-630", "BROKEN_DOWN", "Fuite sur le vérin principal"),
    ("FO-02", "BROKEN_DOWN", "Brûleur 2 en défaut"),
    ("RS-04", "IN_MAINTENANCE", "Remplacement de la torche"),
    ("CU-05", "STOPPED", "Attente de commande client"),
    ("PM-80", "DECOMMISSIONED", "Remplacée par PM-110"),
)

# (famille, tiers, rôle) : SAV, contrats et prestataires habilités.
SUPPORT = (
    ("PRS-H", "Schuler Pressen GmbH", "AFTER_SALES"),
    ("PRS-H", "Hydraulique Sfax Services", "AUTHORIZED_PROVIDER"),
    ("CMP", "Atlas Copco", "MAINTENANCE_CONTRACT"),
    ("FOU", "Électro-Maintenance du Sahel", "AUTHORIZED_PROVIDER"),
)


def _seed_classes(org: Organisation) -> dict[str, AssetClass]:
    found: dict[str, AssetClass] = {}
    for code, name, parent_code, attributes in FAMILIES:
        family = AssetClass.objects.filter(
            organisation=org, kind="MACHINE_FAMILY", code=code
        ).first()
        if family is None:
            family = classes.create_class(
                organisation=org,
                kind="MACHINE_FAMILY",
                code=code,
                name=name,
                parent=found.get(parent_code),
            )
        for rank, (attr_code, label, data_type, required, choices) in enumerate(attributes, 1):
            family.attributes.get_or_create(
                code=attr_code,
                defaults={
                    "label": label,
                    "data_type": data_type,
                    "required": required,
                    "choices": choices,
                    "rank": rank,
                },
            )
        found[code] = family
    for code, name, life, unit in COMPONENT_TYPES:
        kind = AssetClass.objects.filter(organisation=org, kind="COMPONENT_TYPE", code=code).first()
        if kind is None:
            kind = classes.create_class(
                organisation=org,
                kind="COMPONENT_TYPE",
                code=code,
                name=name,
                default_life_value=life,
                default_life_unit=unit,
            )
        found[code] = kind
    return found


def _decimal(value) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _create_machine(row, site, locations, companies, found) -> Asset:
    site_code, code, name, family, location, maker, year, attributes = row
    voltage, power, air, water, shifts, hours, rate, downtime, cost = FAMILY_DEFAULTS[family]
    commissioned = date(year, 3, 1)
    machine = assets.create_asset(
        site=site,
        node_type="MACHINE",
        location=locations[location],
        asset_class=found[family],
        code=code,
        name=name,
        manufacturer=companies.get(maker),
        manufacture_year=year - 1,
        serial_number=f"{code}-{year}",
        supply_voltage_v=_decimal(voltage),
        installed_power_kw=_decimal(power),
        compressed_air_bar=_decimal(air),
        water_required=water,
        shifts_per_day=shifts,
        annual_operating_hours=hours,
        nominal_rate_per_hour=_decimal(rate),
        downtime_cost_per_hour=_decimal(downtime),
        acquisition_cost=_decimal(cost),
        replacement_value=_decimal(cost) * Decimal("1.3"),
        purchase_date=date(year - 1, 11, 15),
        commissioning_date=commissioned,
        warranty_end=date(year + 2, 3, 1),
        attributes=attributes,
    )
    nodes: dict[str, Asset] = {}
    for suffix, node_name, nature, type_code, parent_suffix in STRUCTURES[family]:
        nodes[suffix] = assets.create_asset(
            site=site,
            node_type=nature,
            parent=nodes[parent_suffix] if parent_suffix else machine,
            asset_class=found[type_code],
            code=f"{code}{suffix}",
            name=node_name,
            installed_on=commissioned,
        )
    return machine


def _support(machine: Asset, family: str, companies: dict[str, Company]) -> None:
    pairs = [(name, role) for fam, name, role in SUPPORT if fam == family]
    if family == "ROB" and machine.manufacturer:  # SAV du constructeur du robot
        pairs.append((machine.manufacturer.name, "AFTER_SALES"))
    for name, role in pairs:
        company = companies.get(name)
        if company is None:
            continue
        AssetSupplier.objects.get_or_create(
            asset=machine,
            company=company,
            role=role,
            defaults={"contact": company.contacts.filter(is_primary=True).first()},
        )


@transaction.atomic
def seed_assets(org: Organisation) -> str:
    """Familles, types, machines, composants, statuts, criticité, SAV ; renvoie le résumé."""
    found = _seed_classes(org)
    sites = {site.code: site for site in Site.objects.filter(organisation=org)}
    locations = {
        location.code: location for location in Location.objects.filter(site__organisation=org)
    }
    companies = {company.name: company for company in Company.objects.filter(organisation=org)}
    admin = User.objects.filter(organisation=org, email="admin@demo.gmao").first()
    for row in _machines():
        site_code, code, family = row[0], row[1], row[3]
        site = sites.get(site_code)
        if site is None or row[4] not in locations:
            continue
        machine = Asset.objects.filter(site=site, code=code).first()
        if machine is None:
            machine = _create_machine(row, site, locations, companies, found)
        if not machine.criticality:
            criticality.assess(
                machine, dict(zip(CRITERIA, SCORES[family], strict=True)), user=admin
            )
        _support(machine, family, companies)
    for code, target, reason in STATUSES:
        machine = Asset.objects.filter(site__organisation=org, code=code).first()
        if machine and machine.status == "IN_SERVICE":
            status.change_status(machine, target, reason, user=admin)
    conveyor = Asset.objects.filter(site__organisation=org, code="CV-02").first()
    if conveyor and not conveyor.movements.exists() and "B-S1" in locations:
        movements.move_asset(
            conveyor, location=locations["B-S1"], reason="Réimplantation de la ligne S1", user=admin
        )
    machines = Asset.objects.filter(site__organisation=org, node_type="MACHINE").count()
    parts = Asset.objects.filter(site__organisation=org).exclude(node_type="MACHINE").count()
    return f"{machines} machines ({parts} composants)"


# Modèles de machine (lot 3.2) : (code, nom, famille, constructeur, caractéristiques,
# attributs, nœuds [(suffixe, désignation, nature, type, suffixe du parent)], statut final).
TEMPLATES = (
    (
        "ROB-KR210",
        "Robot de soudure KUKA KR 210",
        "ROB",
        "KUKA Deutschland GmbH",
        {
            "supply_voltage_v": 400,
            "installed_power_kw": "12",
            "weight_kg": "1068",
            "shifts_per_day": 2,
            "annual_operating_hours": 4400,
            "downtime_cost_per_hour": "250",
        },
        {"axes": 6, "payload_kg": 210, "reach_mm": 2700, "process": "Point"},
        (
            ("-M1", "Moteur axe 1", COMP, "MOT", None),
            ("-M2", "Moteur axe 2", COMP, "MOT", None),
            ("-M3", "Moteur axe 3", COMP, "MOT", None),
            ("-RD1", "Réducteur axe 1", COMP, "RED", None),
            ("-TO1", "Torche de soudage", COMP, "TOR", None),
            ("-AR01", "Contrôleur KR C5", SUB, "ARM", None),
            ("-AR01-VA1", "Variateur", COMP, "VAR", "-AR01"),
        ),
        "ACTIVE",
    ),
    (
        "CNC-DMU50",
        "Centre d'usinage 5 axes",
        "CNC",
        None,
        {
            "supply_voltage_v": 400,
            "installed_power_kw": "25",
            "shifts_per_day": 2,
            "annual_operating_hours": 4400,
            "downtime_cost_per_hour": "180",
        },
        {"axes": 5, "spindle": "HSK63", "travel_x_mm": 500},
        (
            ("-GM01", "Broche", SUB, "GRM", None),
            ("-GM01-M1", "Moteur de broche", COMP, "MOT", "-GM01"),
            ("-GM01-RO1", "Roulements de broche", COMP, "ROU", "-GM01"),
            ("-AR01", "Armoire électrique", SUB, "ARM", None),
            ("-AR01-AP1", "Commande numérique", COMP, "API", "-AR01"),
            ("-AR01-VA1", "Variateur de broche", COMP, "VAR", "-AR01"),
        ),
        "ACTIVE",
    ),
    (
        "CNV-RLX",
        "Convoyeur à rouleaux standard",
        "CNV",
        None,
        {"supply_voltage_v": 400, "installed_power_kw": "4", "downtime_cost_per_hour": "120"},
        {"length_m": 15, "conveyor_type": "Rouleaux"},
        (
            ("-M1", "Moteur d'entraînement", COMP, "MOT", None),
            ("-RD1", "Réducteur", COMP, "RED", None),
            ("-RO1", "Roulements", COMP, "ROU", None),
        ),
        "ACTIVE",
    ),
    (
        "FOU-TT",
        "Four de trempe",
        "FOU",
        None,
        {"supply_voltage_v": 400, "installed_power_kw": "80", "water_required": True},
        {"max_temp_c": 900, "heating": "Électrique"},
        (
            ("-BR1", "Brûleur 1", COMP, "BRU", None),
            ("-BR2", "Brûleur 2", COMP, "BRU", None),
            ("-AR01", "Armoire électrique", SUB, "ARM", None),
            ("-AR01-AP1", "Automate", COMP, "API", "-AR01"),
        ),
        "DRAFT",
    ),
)

# (code du modèle, version, site, emplacement, codes, année de mise en service)
TEMPLATE_MACHINES = (
    ("ROB-KR210", 1, "SOU", "C-A1", [f"RS-{n}" for n in range(31, 35)], 2019),
    ("ROB-KR210", 2, "SFX", "B-S2", [f"RS-{n}" for n in range(21, 29)], 2023),
    ("CNC-DMU50", 1, "SFX", "B-U1", [f"CU-{n}" for n in range(11, 15)], 2022),
    ("CNV-RLX", 1, "SOU", "C-A1", [f"CV-{n}" for n in range(21, 26)], 2020),
)


def _template(org: Organisation, spec, found, companies, admin):
    code, name, family, maker, defaults, attributes, nodes, _final = spec
    existing = MachineTemplate.objects.filter(organisation=org, code=code, version=1).first()
    if existing is not None:
        return existing
    template = templates.create_template(
        organisation=org,
        asset_class=found[family],
        code=code,
        name=name,
        manufacturer=companies.get(maker),
        machine_defaults=defaults,
        attributes=attributes,
        user=admin,
    )
    created: dict = {}
    for sequence, (suffix, node_name, nature, type_code, parent) in enumerate(nodes, 1):
        created[suffix] = templates.add_node(
            template,
            parent=created.get(parent),
            code_suffix=suffix,
            name=node_name,
            node_type=nature,
            asset_class=found[type_code],
            sequence=sequence,
            user=admin,
        )
    return template


def _instantiate(template, site, location, codes, year, admin) -> None:
    for number, code in enumerate(codes, 1):
        if Asset.objects.filter(site=site, code=code).exists():
            continue
        machine = templates.instantiate(
            template,
            site=site,
            location=location,
            code=code,
            name=f"{template.name} {code}",
            serial_number=f"{code}-{year}",
            manufacture_year=year - 1,
            commissioning_date=date(year, 1 + number % 12, 1),
            user=admin,
        )
        family = template.asset_class.code
        criticality.assess(machine, dict(zip(CRITERIA, SCORES[family], strict=True)), user=admin)


@transaction.atomic
def seed_templates(org: Organisation) -> str:
    """Modèles de machine et machines créées depuis eux (dont une v1 devenue obsolète)."""
    found = _seed_classes(org)
    sites = {site.code: site for site in Site.objects.filter(organisation=org)}
    locations = {
        (location.site.code, location.code): location
        for location in Location.objects.filter(site__organisation=org).select_related("site")
    }
    companies = {company.name: company for company in Company.objects.filter(organisation=org)}
    admin = User.objects.filter(organisation=org, email="admin@demo.gmao").first()
    first = {spec[0]: _template(org, spec, found, companies, admin) for spec in TEMPLATES}
    for spec in TEMPLATES:
        template = first[spec[0]]
        if spec[-1] == "ACTIVE" and template.status == "DRAFT":
            templates.activate(template, user=admin)

    def place(code, version, site_code, location_code, codes, year):
        template = MachineTemplate.objects.filter(
            organisation=org, code=code, version=version
        ).first()
        site = sites.get(site_code)
        location = locations.get((site_code, location_code))
        if template is None or site is None or location is None:
            return
        if template.status == "ACTIVE":
            _instantiate(template, site, location, codes, year, admin)

    # Version 1 du robot : ses machines d'abord, puis une version 2 (seconde torche) activée.
    place(*TEMPLATE_MACHINES[0])
    if not MachineTemplate.objects.filter(organisation=org, code="ROB-KR210", version=2).exists():
        robot_v2 = templates.new_version(first["ROB-KR210"], user=admin)
        templates.add_node(
            robot_v2,
            code_suffix="-TO2",
            name="Seconde torche",
            node_type=COMP,
            asset_class=found["TOR"],
            sequence=8,
            user=admin,
        )
        templates.activate(robot_v2, user=admin)
    for row in TEMPLATE_MACHINES[1:]:
        place(*row)
    count = MachineTemplate.objects.filter(organisation=org).values("code").distinct().count()
    from_templates = Asset.objects.filter(
        site__organisation=org, node_type="MACHINE", template__isnull=False
    ).count()
    total = Asset.objects.filter(site__organisation=org, node_type="MACHINE").count()
    return (
        f"{count} modèles de machine ({from_templates} machines créées depuis un modèle, "
        f"{total} au total)"
    )


# Nomenclatures (lot 4.2). Pièces de remplacement des composants, par type de composant.
SPARE_BY_TYPE = {
    "MOT": "ELE-MOT",
    "RED": "MEC-RED",
    "ROU": "MEC-ROU",
    "POM": "HYD-POM",
    "VER": "PNE-VER",
    "VAR": "ELN-VAR",
    "API": "ELN-API",
}
# Lignes par type de nœud (« MACHINE » : niveau machine) : (sous-famille, quantité installée).
LINES_BY_TYPE = {
    "MOT": (("MEC-ROU", "2"),),
    "RED": (("MEC-JOI", "2"), ("CSO-HUI", "2.5")),
    "POM": (("HYD-FLT", "1"), ("MEC-JOI", "1"), ("HYD-FLE", "2")),
    "VER": (("MEC-JOI", "1"),),
    "TOR": (("CSO-USU", "4"),),
    "ARM": (("ELE-CON", "3"), ("ELE-FUS", "6"), ("ELN-CAP", "2")),
    "GRH": (("HYD-FLT", "2"), ("HYD-FLE", "4")),
    "GRM": (("MEC-ACC", "1"), ("MEC-COU", "2")),
    "MACHINE": (("CSO-GRA", "1"), ("PNE-DIS", "2"), ("PNE-RAC", "10")),
}
TEXTBOOK_BEARING = "Roulement à billes 6205-2RS 25x52x15"
PM80_SUFFIX = "PM-80"


class _Rotation:
    """Articles d'une sous-famille pris à tour de rôle (hors articles propres à PM-80)."""

    def __init__(self, org):
        from apps.inventory.models import Item

        self.items: dict[str, list] = {}
        rows = (
            Item.objects.filter(organisation=org)
            .exclude(name__endswith=PM80_SUFFIX)
            .select_related("category__parent")
            .order_by("code")
        )
        for item in rows:
            self.items.setdefault(item.category.full_code, []).append(item)
        self.turn: dict[str, int] = {}

    def next(self, full_code: str):
        candidates = self.items.get(full_code) or []
        if not candidates:
            return None
        index = self.turn.get(full_code, 0)
        self.turn[full_code] = index + 1
        return candidates[index % len(candidates)]


def _node_key(node) -> str:
    if node.node_type == "MACHINE":
        return "MACHINE"
    return node.asset_class.code if node.asset_class_id else ""


def _position(label: str, index: int) -> str:
    """Repère « <suffixe du nœud>-<n°> » (« M » au niveau machine)."""
    return f"{label.strip('-') or 'M'}-{index}"[:30]


def _seed_template_bom(org, rotation) -> None:
    """Modèles déjà actifs : écriture directe (le service n'édite que les brouillons)."""
    from apps.assets.models import TemplateBomLine, TemplateNode

    for template in MachineTemplate.objects.filter(organisation=org).order_by("code", "version"):
        if template.bom_lines.exists():
            continue
        nodes = template.nodes.select_related("asset_class").order_by("sequence")
        targets = [(None, "MACHINE", "")] + [
            (node, node.asset_class.code if node.asset_class_id else "", node.code_suffix)
            for node in nodes
        ]
        rows = []
        for node, key, label in targets:
            for index, (full_code, quantity) in enumerate(LINES_BY_TYPE.get(key, ()), 1):
                item = rotation.next(full_code)
                if item is not None:
                    rows.append(
                        TemplateBomLine(
                            template=template,
                            node=node,
                            item=item,
                            installed_quantity=Decimal(quantity),
                            position_ref=_position(label, index),
                        )
                    )
            spare_code = SPARE_BY_TYPE.get(key)
            if node is not None and node.node_type == "COMPONENT" and spare_code:
                spare = rotation.next(spare_code)
                if spare is not None and node.spare_item_id is None:
                    TemplateNode.objects.filter(pk=node.pk).update(spare_item=spare)
        TemplateBomLine.objects.bulk_create(rows)


@transaction.atomic
def seed_bom(org: Organisation) -> str:
    """Nomenclatures, pièces de remplacement et règle 12 (lot 4.2), écrites en masse : les
    règles ci-dessus ne produisent que des lignes valides ; un nœud ou un modèle qui a déjà des
    lignes est laissé tel quel (idempotent)."""
    from apps.assets.models import BomLine, BomSource
    from apps.assets.services import bom
    from apps.inventory.models import Item

    rotation = _Rotation(org)
    _seed_template_bom(org, rotation)
    machines = list(
        Asset.objects.filter(site__organisation=org, node_type="MACHINE")
        .exclude(status="DECOMMISSIONED")
        .order_by("code")
    )
    lines: list = []
    for machine in machines:
        source = BomSource.TEMPLATE if machine.template_id else BomSource.MANUAL
        tree = machine.descendants().select_related("asset_class").order_by("code")
        for node in [machine, *tree]:
            if node.status == "DECOMMISSIONED" or node.bom_lines.exists():
                continue
            key = _node_key(node)
            label = node.code[len(machine.code) :] if node.pk != machine.pk else ""
            for index, (full_code, quantity) in enumerate(LINES_BY_TYPE.get(key, ()), 1):
                item = rotation.next(full_code)
                if item is not None:
                    lines.append(
                        BomLine(
                            asset=node,
                            item=item,
                            installed_quantity=Decimal(quantity),
                            position_ref=_position(label, index),
                            source=source,
                        )
                    )
            spare_code = SPARE_BY_TYPE.get(key)
            if node.node_type == "COMPONENT" and spare_code and not node.spare_item_id:
                spare = rotation.next(spare_code)
                if spare is not None:
                    Asset.objects.filter(pk=node.pk).update(spare_item=spare)
    BomLine.objects.bulk_create(lines)

    # Cas d'école : la presse Schuler PR-400 et son roulement « constructeur » 0815-4471.
    pr400 = next((machine for machine in machines if machine.code == "PR-400"), None)
    textbook = Item.objects.filter(organisation=org, name=TEXTBOOK_BEARING).first()
    if pr400 and textbook and not BomLine.objects.filter(asset=pr400, position_ref="A-12").exists():
        BomLine.objects.create(
            asset=pr400, item=textbook, installed_quantity=4, position_ref="A-12"
        )

    # Chaque article encore inutilisé (hors outillage) rejoint une machine active.
    unused = (
        Item.objects.filter(organisation=org, bom_lines__isnull=True, spare_for__isnull=True)
        .exclude(category__code="OUT")
        .exclude(name__endswith=PM80_SUFFIX)
        .order_by("code")
    )
    BomLine.objects.bulk_create(
        BomLine(
            asset=machines[index % len(machines)],
            item=item,
            installed_quantity=1,
            position_ref=f"S-{index + 1}",
            source=BomSource.MANUAL,
        )
        for index, item in enumerate(unused)
    )

    # PM-80 (réformée au lot 3) : sa nomenclature historique, puis la règle 12.
    pm80 = Asset.objects.filter(site__organisation=org, code="PM-80").first()
    if pm80 is not None and not pm80.bom_lines.exists():
        own = Item.objects.filter(organisation=org, name__endswith=PM80_SUFFIX).order_by("code")
        BomLine.objects.bulk_create(
            BomLine(
                asset=pm80,
                item=item,
                installed_quantity=1,
                position_ref=f"P-{index}",
                source=BomSource.IMPORT,
            )
            for index, item in enumerate(own, 1)
        )
        admin = User.objects.filter(organisation=org, email="admin@demo.gmao").first()
        bom.flag_orphan_items(pm80, user=admin)

    total = BomLine.objects.filter(asset__site__organisation=org).count()
    with_lines = (
        Asset.objects.filter(site__organisation=org, node_type="MACHINE", bom_lines__isnull=False)
        .distinct()
        .count()
    )
    spares = Asset.objects.filter(site__organisation=org, spare_item__isnull=False).count()
    to_review = Item.objects.filter(organisation=org, review_status="TO_REVIEW").count()
    return (
        f"{total} lignes de nomenclature sur {with_lines} machines, "
        f"{spares} pièces de remplacement, {to_review} articles à revoir"
    )
