"""Jeu de démonstration : 150 articles en 7 familles et 21 sous-familles, avec références et
équivalences. Idempotent : un article est repéré par sa sous-famille et sa désignation.

Cas d'école (SPEC 10.1) : le roulement que Schuler vend sous la référence « 0815-4471 » est un
roulement SKF 6205-2RS standard, dont le FAG 6205-2RSR est l'équivalent total.
"""

from decimal import Decimal

from django.db import transaction

from apps.core.models import Company, Organisation, UnitOfMeasure, User
from apps.inventory.models import Item, ItemCategory, ItemEquivalence
from apps.inventory.references import normalize
from apps.inventory.services import categories, designation, items, references

# (code, nom, famille technique, attributs [(code, libellé, type, dans la désignation)],
#  sous-familles [(code, nom, gabarit, attributs)])
FAMILIES = (
    (
        "MEC",
        "Mécanique",
        "MECHANICAL",
        [],
        [
            (
                "ROU",
                "Roulements",
                "Roulement à billes {ref} {d}x{D}x{B}",
                [
                    ("ref", "Référence", "TEXT", True),
                    ("brand", "Marque", "TEXT", False),
                    ("d", "d (mm)", "NUMBER", True),
                    ("D", "D (mm)", "NUMBER", True),
                    ("B", "B (mm)", "NUMBER", True),
                ],
            ),
            (
                "COU",
                "Courroies",
                "Courroie trapézoïdale {profile} {length}",
                [("profile", "Profil", "TEXT", True), ("length", "Longueur (mm)", "NUMBER", True)],
            ),
            ("JOI", "Joints", "", [("material", "Matière", "TEXT", False)]),
            ("ACC", "Accouplements", "", []),
            ("RED", "Réducteurs", "", [("ratio", "Rapport", "TEXT", False)]),
        ],
    ),
    (
        "ELE",
        "Électrique",
        "ELECTRICAL",
        [("voltage_v", "Tension (V)", "NUMBER", False)],
        [
            (
                "MOT",
                "Moteurs",
                "Moteur asynchrone {power} kW {poles} pôles",
                [("power", "Puissance (kW)", "NUMBER", True), ("poles", "Pôles", "NUMBER", True)],
            ),
            ("CON", "Contacteurs", "", []),
            ("FUS", "Fusibles", "", []),
        ],
    ),
    (
        "ELN",
        "Électronique",
        "ELECTRONIC",
        [],
        [
            ("VAR", "Variateurs", "", []),
            ("API", "Automates et cartes", "", []),
            ("CAP", "Capteurs", "", []),
        ],
    ),
    (
        "PNE",
        "Pneumatique",
        "PNEUMATIC",
        [],
        [("VER", "Vérins", "", []), ("DIS", "Distributeurs", "", []), ("RAC", "Raccords", "", [])],
    ),
    (
        "HYD",
        "Hydraulique",
        "HYDRAULIC",
        [],
        [("POM", "Pompes", "", []), ("FLT", "Filtres", "", []), ("FLE", "Flexibles", "", [])],
    ),
    (
        "CSO",
        "Consommable",
        "CONSUMABLE",
        [],
        [
            ("GRA", "Graisses", "", []),
            ("HUI", "Huiles", "", []),
            ("USU", "Pièces d'usure de soudage", "", []),
        ],
    ),
    ("OUT", "Outillage", "TOOLING", [], [("OUT", "Outillage", "", [])]),
)

# Roulements 6200 à 6210 : (série, d, D, B).
BEARINGS = (
    ("6200", 10, 30, 9),
    ("6201", 12, 32, 10),
    ("6202", 15, 35, 11),
    ("6203", 17, 40, 12),
    ("6204", 20, 47, 14),
    ("6205", 25, 52, 15),
    ("6206", 30, 62, 16),
    ("6207", 35, 72, 17),
    ("6208", 40, 80, 18),
    ("6209", 45, 85, 19),
    ("6210", 50, 90, 20),
)

VIT, IMP, STD = "VITAL", "IMPORTANT", "STANDARD"
STRAT, CONS, REP = "is_strategic", "is_consumable", "is_repairable"

# Autres articles : sous-famille → [(désignation, unité, criticité, types, coût TND, extra)].
CATALOGUE = {
    "COU": [
        (None, "pce", IMP, (), "28", {"attributes": {"profile": profile, "length": length}})
        for profile, length in (
            ("SPZ", 1000),
            ("SPZ", 1250),
            ("SPA", 1250),
            ("SPA", 1600),
            ("SPB", 1800),
            ("SPB", 2240),
            ("SPC", 2500),
            ("SPC", 3150),
        )
    ],
    "JOI": [
        ("Joint à lèvre NBR 25x52x7", "pce", STD, (CONS,), "4.5", {"expiry": 1825}),
        ("Joint à lèvre FKM 25x52x7", "pce", STD, (CONS,), "11", {"expiry": 1825}),
        ("Joint à lèvre NBR 40x62x8", "pce", STD, (CONS,), "5.2", {"expiry": 1825}),
        ("Joint torique NBR 50x3", "pce", STD, (CONS,), "1.2", {"expiry": 1825}),
        ("Joint torique FKM 50x3", "pce", STD, (CONS,), "3.4", {"expiry": 1825}),
        ("Kit joints vérin Ø63", "pce", IMP, (CONS,), "65", {"expiry": 1825}),
        ("Kit joints vérin Ø100", "pce", IMP, (CONS,), "92", {"expiry": 1825}),
        ("Joint de culasse compresseur GA30", "pce", IMP, (CONS,), "48", {}),
    ],
    "ACC": [
        ("Accouplement élastique ROTEX 28", "pce", IMP, (), "120", {}),
        ("Accouplement élastique ROTEX 38", "pce", IMP, (), "165", {}),
        ("Accouplement à denture GE 42", "pce", IMP, (), "240", {}),
        ("Limiteur de couple SK 30", "pce", VIT, (STRAT,), "890", {}),
        ("Étoile élastomère ROTEX 28", "pce", STD, (CONS,), "18", {}),
        ("Accouplement à griffes PM-80", "pce", IMP, (), "310", {}),
    ],
    "RED": [
        ("Réducteur à arbres parallèles i=15", "pce", IMP, (REP,), "2400", {}),
        ("Réducteur roue et vis i=30", "pce", IMP, (REP,), "1650", {}),
        ("Réducteur planétaire robot axe 1", "pce", VIT, (STRAT, REP), "7800", {}),
        ("Réducteur convoyeur i=25", "pce", IMP, (REP,), "1900", {}),
        ("Réducteur pompe doseuse", "pce", STD, (REP,), "980", {}),
    ],
    "MOT": [
        (
            None,
            "pce",
            VIT if power >= 11 else IMP,
            (STRAT, REP) if power >= 11 else (REP,),
            str(400 + power * 90),
            {"attributes": {"power": power, "poles": 4, "voltage_v": 400}},
        )
        for power in (
            Decimal("0.75"),
            Decimal("1.5"),
            Decimal("2.2"),
            4,
            Decimal("5.5"),
            Decimal("7.5"),
            11,
            15,
            22,
            30,
        )
    ],
    "CON": [
        (f"Contacteur LC1D{rating} bobine 24 V", "pce", STD, (), str(60 + rating * 3), {})
        for rating in (9, 12, 18, 25, 32, 40, 65)
    ],
    "FUS": [
        (f"Fusible gG 10x38 {rating} A", "pce", STD, (CONS,), "3.5", {})
        for rating in (2, 4, 6, 10, 16, 20, 32)
    ],
    "VAR": [
        (f"Variateur de vitesse {power} kW", "pce", VIT, (STRAT, REP), str(900 + power * 120), {})
        for power in (2, 4, 7, 11, 15, 22, 37)
    ],
    "API": [
        ("Carte d'entrées TOR 32 voies", "pce", VIT, (STRAT,), "1450", {}),
        ("Carte de sorties TOR 32 voies", "pce", VIT, (STRAT,), "1520", {}),
        ("Module d'alimentation 24 V 10 A", "pce", VIT, (STRAT,), "780", {}),
        ("Unité centrale automate", "pce", VIT, (STRAT, REP), "6200", {}),
        ("Carte de communication Profinet", "pce", VIT, (STRAT,), "1980", {}),
        ("Pupitre opérateur 7 pouces", "pce", VIT, (REP,), "2650", {}),
        ("Carte d'axe PM-80", "pce", VIT, (STRAT, REP), "4300", {}),
    ],
    "CAP": [
        ("Détecteur inductif M12 PNP", "pce", STD, (), "45", {}),
        ("Détecteur inductif M18 PNP", "pce", STD, (), "52", {}),
        ("Cellule photoélectrique reflex", "pce", STD, (), "118", {}),
        ("Capteur de pression 0-250 bar", "pce", IMP, (), "390", {}),
        ("Sonde de température PT100", "pce", STD, (), "85", {}),
        ("Codeur incrémental 1024 pts", "pce", IMP, (REP,), "640", {}),
        ("Barrière immatérielle de sécurité", "pce", VIT, (STRAT,), "2750", {}),
        ("Fin de course à levier", "pce", STD, (), "68", {}),
    ],
    "VER": [
        ("Vérin ISO 15552 Ø32 course 100", "pce", STD, (REP,), "210", {}),
        ("Vérin ISO 15552 Ø50 course 160", "pce", IMP, (REP,), "320", {}),
        ("Vérin ISO 15552 Ø63 course 200", "pce", IMP, (REP,), "410", {}),
        ("Vérin ISO 15552 Ø100 course 250", "pce", IMP, (REP,), "690", {}),
        ("Vérin compact Ø25 course 25", "pce", STD, (), "125", {}),
        ("Vérin de bridage soudure Ø40", "pce", IMP, (REP,), "380", {}),
        ("Vérin rotatif 90°", "pce", IMP, (), "540", {}),
        ("Vérin de bridage Ø80 PM-80", "pce", IMP, (REP,), "760", {}),
    ],
    "DIS": [
        ("Distributeur 5/2 monostable G1/4", "pce", STD, (), "185", {}),
        ("Distributeur 5/2 bistable G1/4", "pce", STD, (), "210", {}),
        ("Distributeur 5/3 centre fermé G1/4", "pce", IMP, (), "260", {}),
        ("Électrovanne 3/2 G1/8", "pce", STD, (), "95", {}),
        ("Îlot de distribution 8 postes", "pce", IMP, (REP,), "1350", {}),
        ("Bobine 24 V CC pour distributeur", "pce", STD, (CONS,), "38", {}),
    ],
    "RAC": [
        ("Raccord instantané droit G1/4 Ø8", "pce", STD, (CONS,), "4.8", {}),
        ("Raccord instantané coudé G1/4 Ø8", "pce", STD, (CONS,), "5.6", {}),
        ("Raccord instantané droit G3/8 Ø10", "pce", STD, (CONS,), "6.2", {}),
        ("Té instantané Ø8", "pce", STD, (CONS,), "5.1", {}),
        ("Silencieux G1/4", "pce", STD, (CONS,), "3.9", {}),
        ("Coupleur rapide DN7", "pce", STD, (CONS,), "12", {}),
        ("Tube polyuréthane Ø8", "m", STD, (CONS,), "2.4", {}),
    ],
    "POM": [
        ("Pompe à palettes 40 cm³", "pce", VIT, (STRAT, REP), "3200", {}),
        ("Pompe à engrenages 16 cm³", "pce", VIT, (REP,), "1450", {}),
        ("Pompe à pistons axiaux 71 cm³", "pce", VIT, (STRAT, REP), "9800", {}),
        ("Pompe de lubrification centralisée", "pce", VIT, (REP,), "2100", {}),
        ("Pompe de circulation eau de trempe", "pce", VIT, (STRAT, REP), "2600", {}),
    ],
    "FLT": [
        ("Cartouche filtre retour 10 µm", "pce", IMP, (CONS,), "95", {}),
        ("Cartouche filtre pression 3 µm", "pce", IMP, (CONS,), "160", {}),
        ("Filtre d'aspiration 125 µm", "pce", STD, (CONS,), "70", {}),
        ("Filtre à air compresseur GA30", "pce", STD, (CONS,), "85", {}),
        ("Filtre séparateur d'huile GA30", "pce", IMP, (CONS,), "240", {}),
        ("Filtre à air cabine de peinture", "pce", STD, (CONS,), "55", {}),
    ],
    "FLE": [
        ("Flexible hydraulique 2SN DN10", "m", IMP, (CONS,), "24", {}),
        ("Flexible hydraulique 2SN DN16", "m", IMP, (CONS,), "36", {}),
        ("Flexible hydraulique 4SH DN20", "m", IMP, (CONS,), "58", {}),
        ("Embout à sertir DN10", "pce", STD, (CONS,), "9", {}),
        ("Embout à sertir DN16", "pce", STD, (CONS,), "13", {}),
        ("Flexible d'air comprimé DN12", "m", STD, (CONS,), "11", {}),
    ],
    "GRA": [
        (
            name,
            "pce",
            STD,
            (CONS,),
            cost,
            {"purchase": ("boîte", 12), "expiry": 730, "storage": "Au sec, entre 5 et 30 °C."},
        )
        for name, cost in (
            ("Graisse lithium EP2 cartouche 400 g", "14"),
            ("Graisse haute température cartouche 400 g", "22"),
            ("Graisse alimentaire H1 cartouche 400 g", "26"),
            ("Graisse pour roulements de broche 400 g", "48"),
        )
    ],
    "HUI": [
        (name, "L", STD, (CONS,), cost, {"expiry": 1825, "storage": "Fûts couverts, à l'abri."})
        for name, cost in (
            ("Huile hydraulique HM 46", "9.5"),
            ("Huile de réducteur CLP 220", "14"),
            ("Huile compresseur ISO VG 46", "18"),
            ("Huile de coupe soluble", "11"),
        )
    ],
    "USU": [
        ("Buse de gaz torche MIG 16 mm", "pce", STD, (CONS,), "9", {}),
        ("Tube contact M8 Ø1,2", "pce", STD, (CONS,), "2.5", {}),
        ("Porte-tube contact", "pce", STD, (CONS,), "14", {}),
        ("Électrode de soudage par points CuCrZr", "pce", IMP, (CONS,), "28", {}),
        ("Gaine guide-fil 5 m", "pce", STD, (CONS,), "45", {}),
    ],
    "OUT": [
        ("Clé dynamométrique 40-200 N·m", "pce", STD, (), "520", {}),
        ("Extracteur de roulements 3 griffes", "pce", STD, (), "380", {}),
        ("Jeu de clés Allen 1,5 à 10", "pce", STD, (), "65", {"policy": "NON_STOCKED"}),
        ("Pince à sertir les flexibles", "pce", IMP, (), "4200", {}),
    ],
}

# Références constructeur (le cas d'école d'abord) : (désignation, tiers, référence).
BUILDER_REFERENCES = (
    ("Roulement à billes 6205-2RS 25x52x15", "Schuler Pressen GmbH", "0815-4471"),
    ("Moteur asynchrone 15 kW 4 pôles", "Schuler Pressen GmbH", "SCH-M-15-2231"),
    ("Réducteur planétaire robot axe 1", "KUKA Deutschland GmbH", "00-198-466"),
    ("Variateur de vitesse 7 kW", "KUKA Deutschland GmbH", "00-145-512"),
    ("Filtre séparateur d'huile GA30", "Atlas Copco", "2911 0122 00"),
)

# Équivalences : (article, équivalent qui peut le remplacer, interchangeabilité, deux sens,
# conditions).
EQUIVALENCES = (
    (
        "Joint à lèvre NBR 25x52x7",
        "Joint à lèvre FKM 25x52x7",
        "TOTAL",
        False,
        "",
    ),
    (
        "Joint à lèvre FKM 25x52x7",
        "Joint à lèvre NBR 25x52x7",
        "PARTIAL",
        False,
        "Température inférieure à 100 °C, sans contact avec les huiles de synthèse.",
    ),
    (
        "Joint torique NBR 50x3",
        "Joint torique FKM 50x3",
        "TOTAL",
        False,
        "",
    ),
    (
        "Graisse lithium EP2 cartouche 400 g",
        "Graisse haute température cartouche 400 g",
        "PARTIAL",
        True,
        "Hors graissage des roulements de broche ; ne pas mélanger deux graisses.",
    ),
)


def _categories(org: Organisation) -> dict[str, ItemCategory]:
    found: dict[str, ItemCategory] = {}
    for code, name, technical, attributes, subfamilies in FAMILIES:
        family = ItemCategory.objects.filter(organisation=org, parent=None, code=code).first()
        if family is None:
            family = categories.create_category(
                organisation=org, code=code, name=name, technical_family=technical
            )
            for rank, (attr, label, kind, in_designation) in enumerate(attributes, 1):
                family.attributes.create(
                    code=attr, label=label, data_type=kind, rank=rank, in_designation=in_designation
                )
        for sub_code, sub_name, template, sub_attributes in subfamilies:
            sub = ItemCategory.objects.filter(
                organisation=org, parent=family, code=sub_code
            ).first()
            if sub is None:
                sub = categories.create_category(
                    organisation=org, parent=family, code=sub_code, name=sub_name
                )
                for rank, (attr, label, kind, in_designation) in enumerate(sub_attributes, 1):
                    sub.attributes.create(
                        code=attr,
                        label=label,
                        data_type=kind,
                        rank=rank,
                        in_designation=in_designation,
                    )
                if template:
                    # Le gabarit ne cite que des caractéristiques existantes : il vient après.
                    categories.update_category(sub, designation_template=template)
            found[sub_code] = sub
    return found


def _item(org, sub, units, admin, *, name, unit, criticality, flags, cost, extra) -> Item:
    attributes = extra.get("attributes", {})
    # Même conversion qu'à la création (« 0,75 kW ») : la désignation sert de clé.
    wanted = name or designation.preview(sub, attributes)
    existing = Item.objects.filter(organisation=org, category=sub, name=wanted).first()
    if existing is not None:
        return existing
    fields = {
        "criticality": criticality,
        "reference_cost": Decimal(cost),
        **{flag: True for flag in flags},
    }
    if "purchase" in extra:
        purchase, factor = extra["purchase"]
        fields.update(purchase_unit=units[purchase], purchase_factor=Decimal(factor))
    if "expiry" in extra:
        fields.update(has_expiry=True, shelf_life_days=extra["expiry"])
    if "storage" in extra:
        fields["storage_conditions"] = extra["storage"]
    if "policy" in extra:
        fields["stock_policy"] = extra["policy"]
    return items.create_item(
        organisation=org,
        category=sub,
        stock_unit=units[unit],
        name=wanted,
        attributes=attributes,
        user=admin,
        **fields,
    )


def _reference(item, reference_type, reference, company, admin) -> None:
    exists = item.references.filter(
        reference_type=reference_type, company=company, normalized=normalize(reference)
    ).exists()
    if not exists:
        references.add_reference(
            item, reference_type=reference_type, reference=reference, company=company, user=admin
        )


def _equivalence(item, other, interchangeability, two_way, conditions, admin) -> None:
    if ItemEquivalence.objects.filter(item=item, equivalent_item=other).exists():
        return
    references.add_equivalence(
        item,
        equivalent_item=other,
        interchangeability=interchangeability,
        two_way=two_way,
        conditions=conditions,
        user=admin,
    )


@transaction.atomic
def seed_items(org: Organisation) -> str:
    """Catalogue de démonstration (lot 4.1)."""
    subs = _categories(org)
    units = {unit.code: unit for unit in UnitOfMeasure.objects.filter(organisation=org)}
    admin = User.objects.filter(organisation=org, email="admin@demo.gmao").first()
    companies = {company.name: company for company in Company.objects.filter(organisation=org)}
    skf = companies.get("SKF Tunisie")

    # Roulements : une version SKF et une version FAG de chaque série, équivalentes. FAG n'est
    # pas un tiers de la démonstration (15 tiers) : sa référence OEM reste sans tiers.
    for series, d, big_d, width in BEARINGS:
        vital = series in ("6205", "6206")
        if vital:
            criticality = "VITAL"
        else:
            criticality = "IMPORTANT" if int(series) >= 6206 else "STANDARD"
        pair = []
        for brand, suffix, company, oem in (
            ("SKF", "2RS", skf, "2RSH"),
            ("FAG", "2RSR", None, "2RSR"),
        ):
            attributes = {
                "ref": f"{series}-{suffix}",
                "brand": brand,
                "d": d,
                "D": big_d,
                "B": width,
            }
            item = _item(
                org,
                subs["ROU"],
                units,
                admin,
                name="",
                unit="pce",
                criticality=criticality,
                flags=(STRAT,) if vital else (),
                cost=str(12 + (int(series) - 6200) * 4),
                extra={"attributes": attributes},
            )
            _reference(item, "OEM", f"{series}-{oem}", company, admin)
            pair.append(item)
        _equivalence(pair[0], pair[1], "TOTAL", True, "", admin)

    for sub_code, rows in CATALOGUE.items():
        for name, unit, criticality, flags, cost, extra in rows:
            _item(
                org,
                subs[sub_code],
                units,
                admin,
                name=name or "",
                unit=unit,
                criticality=criticality,
                flags=flags,
                cost=cost,
                extra=extra,
            )

    by_name = {item.name: item for item in Item.objects.filter(organisation=org)}
    for name, maker, reference in BUILDER_REFERENCES:
        if name in by_name and maker in companies:
            _reference(by_name[name], "MACHINE_BUILDER", reference, companies[maker], admin)
    for name, other, interchangeability, two_way, conditions in EQUIVALENCES:
        _equivalence(by_name[name], by_name[other], interchangeability, two_way, conditions, admin)

    count = Item.objects.filter(organisation=org).count()
    families = ItemCategory.objects.filter(organisation=org, parent__isnull=True).count()
    subfamilies = ItemCategory.objects.filter(organisation=org, parent__isnull=False).count()
    return f"{count} articles ({families} familles, {subfamilies} sous-familles)"
