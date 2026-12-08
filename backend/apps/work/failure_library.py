"""Bibliothèque par défaut des codes de défaillance (E33), inspirée de l'ISO 14224 :
Classe → Problème → Cause → Remède. Codes : classe `MEC`, problème `MEC-VIB`, cause `MEC-VIB-C1`,
remède `MEC-VIB-C1-R1`. Chaque organisation la reçoit et peut la compléter ou la désactiver."""

# (code, libellé FR, libellé EN, problèmes)
# problème : (code, FR, EN, causes) ; cause : (FR, EN, remèdes) ; remède : (FR, EN)
LIBRARY = (
    (
        "MEC",
        "Mécanique",
        "Mechanical",
        (
            (
                "MEC-VIB",
                "Vibrations anormales",
                "Abnormal vibrations",
                (
                    (
                        "Roulement usé",
                        "Worn bearing",
                        (
                            ("Remplacement du roulement", "Bearing replacement"),
                            ("Lubrification et resserrage", "Lubrication and retightening"),
                        ),
                    ),
                    (
                        "Désalignement",
                        "Misalignment",
                        (
                            ("Réalignement", "Realignment"),
                            ("Remplacement de l'accouplement", "Coupling replacement"),
                        ),
                    ),
                ),
            ),
            (
                "MEC-FUI",
                "Fuite (graisse, huile)",
                "Leak (grease, oil)",
                (
                    (
                        "Joint détérioré",
                        "Damaged seal",
                        (
                            ("Remplacement du joint", "Seal replacement"),
                            ("Remplacement du jeu de joints", "Seal kit replacement"),
                        ),
                    ),
                    (
                        "Raccord desserré",
                        "Loose fitting",
                        (
                            ("Resserrage", "Retightening"),
                            ("Remplacement du raccord", "Fitting replacement"),
                        ),
                    ),
                ),
            ),
            (
                "MEC-BLQ",
                "Blocage ou grippage",
                "Seizure or jamming",
                (
                    (
                        "Défaut de lubrification",
                        "Lack of lubrication",
                        (
                            ("Nettoyage et graissage", "Cleaning and greasing"),
                            ("Remplacement de la pièce grippée", "Seized part replacement"),
                        ),
                    ),
                    (
                        "Corps étranger",
                        "Foreign object",
                        (
                            ("Démontage et nettoyage", "Dismantling and cleaning"),
                            ("Pose d'une protection", "Guard installation"),
                        ),
                    ),
                ),
            ),
        ),
    ),
    (
        "ELE",
        "Électrique",
        "Electrical",
        (
            (
                "ELE-DIS",
                "Disjonction",
                "Tripping",
                (
                    (
                        "Surcharge",
                        "Overload",
                        (
                            ("Réglage de la protection", "Protection setting"),
                            ("Réduction de la charge", "Load reduction"),
                        ),
                    ),
                    (
                        "Défaut d'isolement",
                        "Insulation fault",
                        (
                            ("Remplacement du câble", "Cable replacement"),
                            ("Séchage et contrôle d'isolement", "Drying and insulation test"),
                        ),
                    ),
                ),
            ),
            (
                "ELE-MOT",
                "Moteur en défaut",
                "Motor fault",
                (
                    (
                        "Bobinage grillé",
                        "Burnt winding",
                        (
                            ("Rebobinage", "Rewinding"),
                            ("Remplacement du moteur", "Motor replacement"),
                        ),
                    ),
                    (
                        "Variateur en défaut",
                        "Drive fault",
                        (
                            ("Réinitialisation et paramétrage", "Reset and configuration"),
                            ("Remplacement du variateur", "Drive replacement"),
                        ),
                    ),
                ),
            ),
            (
                "ELE-ALI",
                "Défaut d'alimentation",
                "Power supply fault",
                (
                    (
                        "Contacteur défectueux",
                        "Faulty contactor",
                        (
                            ("Remplacement du contacteur", "Contactor replacement"),
                            ("Nettoyage des contacts", "Contact cleaning"),
                        ),
                    ),
                    (
                        "Fusible ou disjoncteur hors service",
                        "Blown fuse or tripped breaker",
                        (
                            ("Remplacement du fusible", "Fuse replacement"),
                            ("Remplacement du disjoncteur", "Breaker replacement"),
                        ),
                    ),
                ),
            ),
        ),
    ),
    (
        "HYD",
        "Hydraulique et pneumatique",
        "Hydraulic and pneumatic",
        (
            (
                "HYD-FUI",
                "Fuite hydraulique ou pneumatique",
                "Hydraulic or pneumatic leak",
                (
                    (
                        "Flexible percé",
                        "Burst hose",
                        (
                            ("Remplacement du flexible", "Hose replacement"),
                            ("Sertissage d'un nouvel embout", "New end fitting crimping"),
                        ),
                    ),
                    (
                        "Joint de vérin usé",
                        "Worn cylinder seal",
                        (
                            ("Remplacement des joints du vérin", "Cylinder seal replacement"),
                            ("Échange standard du vérin", "Cylinder exchange"),
                        ),
                    ),
                ),
            ),
            (
                "HYD-PRE",
                "Perte de pression",
                "Pressure loss",
                (
                    (
                        "Pompe usée",
                        "Worn pump",
                        (
                            ("Remplacement de la pompe", "Pump replacement"),
                            ("Révision de la pompe", "Pump overhaul"),
                        ),
                    ),
                    (
                        "Filtre colmaté",
                        "Clogged filter",
                        (
                            ("Remplacement du filtre", "Filter replacement"),
                            ("Vidange et filtration de l'huile", "Oil change and filtration"),
                        ),
                    ),
                ),
            ),
            (
                "HYD-VER",
                "Vérin lent ou bloqué",
                "Slow or stuck cylinder",
                (
                    (
                        "Distributeur grippé",
                        "Sticking valve",
                        (
                            ("Nettoyage du distributeur", "Valve cleaning"),
                            ("Remplacement du distributeur", "Valve replacement"),
                        ),
                    ),
                    (
                        "Tige de vérin rayée",
                        "Scored cylinder rod",
                        (
                            ("Remplacement de la tige", "Rod replacement"),
                            ("Remplacement du vérin", "Cylinder replacement"),
                        ),
                    ),
                ),
            ),
        ),
    ),
    (
        "AUT",
        "Automatisme et instrumentation",
        "Automation and instrumentation",
        (
            (
                "AUT-CAP",
                "Capteur défaillant",
                "Faulty sensor",
                (
                    (
                        "Capteur déréglé",
                        "Misadjusted sensor",
                        (
                            ("Réglage du capteur", "Sensor adjustment"),
                            ("Nettoyage du capteur", "Sensor cleaning"),
                        ),
                    ),
                    (
                        "Capteur hors service",
                        "Dead sensor",
                        (
                            ("Remplacement du capteur", "Sensor replacement"),
                            ("Remplacement du câble du capteur", "Sensor cable replacement"),
                        ),
                    ),
                ),
            ),
            (
                "AUT-API",
                "Défaut d'automate ou de programme",
                "PLC or program fault",
                (
                    (
                        "Erreur de programme",
                        "Program error",
                        (
                            ("Correction du programme", "Program correction"),
                            ("Rechargement de la sauvegarde", "Backup reload"),
                        ),
                    ),
                    (
                        "Carte d'entrées-sorties hors service",
                        "Faulty I/O card",
                        (
                            ("Remplacement de la carte", "Card replacement"),
                            ("Réaffectation de la voie", "Channel reassignment"),
                        ),
                    ),
                ),
            ),
            (
                "AUT-COM",
                "Perte de communication",
                "Communication loss",
                (
                    (
                        "Câble réseau endommagé",
                        "Damaged network cable",
                        (
                            ("Remplacement du câble", "Cable replacement"),
                            ("Remplacement du connecteur", "Connector replacement"),
                        ),
                    ),
                    (
                        "Module réseau en défaut",
                        "Faulty network module",
                        (
                            ("Redémarrage et paramétrage", "Restart and configuration"),
                            ("Remplacement du module", "Module replacement"),
                        ),
                    ),
                ),
            ),
        ),
    ),
    (
        "UTI",
        "Utilités et fluides",
        "Utilities and fluids",
        (
            (
                "UTI-AIR",
                "Air comprimé insuffisant",
                "Insufficient compressed air",
                (
                    (
                        "Fuite sur le réseau d'air",
                        "Air network leak",
                        (
                            ("Recherche et réparation de fuite", "Leak detection and repair"),
                            ("Remplacement du raccord", "Fitting replacement"),
                        ),
                    ),
                    (
                        "Compresseur en défaut",
                        "Compressor fault",
                        (
                            ("Entretien du compresseur", "Compressor servicing"),
                            ("Remplacement du séparateur", "Separator replacement"),
                        ),
                    ),
                ),
            ),
            (
                "UTI-REF",
                "Refroidissement insuffisant",
                "Insufficient cooling",
                (
                    (
                        "Échangeur encrassé",
                        "Fouled heat exchanger",
                        (
                            ("Nettoyage de l'échangeur", "Exchanger cleaning"),
                            ("Remplacement de l'échangeur", "Exchanger replacement"),
                        ),
                    ),
                    (
                        "Ventilateur en défaut",
                        "Fan fault",
                        (
                            ("Remplacement du ventilateur", "Fan replacement"),
                            ("Nettoyage des grilles", "Grille cleaning"),
                        ),
                    ),
                ),
            ),
            (
                "UTI-EAU",
                "Fuite d'eau",
                "Water leak",
                (
                    (
                        "Tuyauterie corrodée",
                        "Corroded piping",
                        (
                            ("Remplacement du tronçon", "Pipe section replacement"),
                            ("Pose d'un collier de réparation", "Repair clamp installation"),
                        ),
                    ),
                    (
                        "Vanne défectueuse",
                        "Faulty valve",
                        (
                            ("Remplacement de la vanne", "Valve replacement"),
                            ("Remplacement du presse-étoupe", "Gland packing replacement"),
                        ),
                    ),
                ),
            ),
        ),
    ),
)


def flatten():
    """Lignes `(code, code du parent, libellé FR, libellé EN)` dans l'ordre de l'arbre."""
    for class_code, class_fr, class_en, problems in LIBRARY:
        yield class_code, None, class_fr, class_en
        for problem_code, problem_fr, problem_en, causes in problems:
            yield problem_code, class_code, problem_fr, problem_en
            for cause_index, (cause_fr, cause_en, remedies) in enumerate(causes, start=1):
                cause_code = f"{problem_code}-C{cause_index}"
                yield cause_code, problem_code, cause_fr, cause_en
                for remedy_index, (remedy_fr, remedy_en) in enumerate(remedies, start=1):
                    yield f"{cause_code}-R{remedy_index}", cause_code, remedy_fr, remedy_en
