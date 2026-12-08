"""Registre des listes de valeurs paramétrables (SPEC § 1) et de leurs valeurs par défaut.

Chaque lot ajoute ses listes ici. Une *catégorie système* relie une valeur à un sens que le
code connaît (ex. CORRECTIVE pour un type d'OT) : l'organisation renomme ou complète ses
valeurs, l'application continue de savoir laquelle est « corrective ».
"""

from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class LookupDefault:
    code: str
    label_fr: str
    label_en: str
    system_category: str = ""
    color: str = ""
    rank: int = 0


@dataclass(frozen=True)
class LookupDomain:
    code: str
    label: str
    categories: tuple[tuple[str, str], ...] = ()
    defaults: tuple[LookupDefault, ...] = ()

    @property
    def category_codes(self) -> set[str]:
        return {code for code, _label in self.categories}


def _ranked(*values: LookupDefault) -> tuple[LookupDefault, ...]:
    """Rang de 10 en 10, dans l'ordre donné."""
    return tuple(
        LookupDefault(v.code, v.label_fr, v.label_en, v.system_category, v.color, (i + 1) * 10)
        for i, v in enumerate(values)
    )


D = LookupDefault

DOMAINS: dict[str, LookupDomain] = {
    domain.code: domain
    for domain in (
        LookupDomain(
            "wo_type",
            _("Types d'OT"),
            # Les sept types de SPEC 6 (E32).
            (
                ("CORRECTIVE", _("Correctif")),
                ("PREVENTIVE_TIME", _("Préventif systématique")),
                ("PREVENTIVE_CONDITION", _("Préventif conditionnel")),
                ("PREDICTIVE", _("Prédictif")),
                ("IMPROVEMENT", _("Amélioratif")),
                ("REGULATORY", _("Réglementaire")),
                ("SAFETY", _("Sécurité")),
                ("REPAIR", _("Réparation de pièce")),
            ),
            _ranked(
                D("CORR", "Correctif", "Corrective", "CORRECTIVE"),
                D("PREV", "Préventif systématique", "Time-based preventive", "PREVENTIVE_TIME"),
                D(
                    "PCOND",
                    "Préventif conditionnel",
                    "Condition-based preventive",
                    "PREVENTIVE_CONDITION",
                ),
                D("PRED", "Prédictif", "Predictive", "PREDICTIVE"),
                D("AMEL", "Amélioratif", "Improvement", "IMPROVEMENT"),
                D("REGL", "Réglementaire", "Regulatory", "REGULATORY"),
                D("SECU", "Sécurité", "Safety", "SAFETY"),
                # Lot 20.2 : réparation interne d'une unité sérialisée (hors MTBF).
                D("REPA", "Réparation de pièce", "Part repair", "REPAIR"),
            ),
        ),
        LookupDomain(
            "priority",
            _("Priorités"),
            (
                ("P1", _("Priorité 1")),
                ("P2", _("Priorité 2")),
                ("P3", _("Priorité 3")),
                ("P4", _("Priorité 4")),
                ("P5", _("Priorité 5")),
            ),
            _ranked(
                D("P1", "Urgente", "Urgent", "P1", "#dc2626"),
                D("P2", "Haute", "High", "P2", "#ea580c"),
                D("P3", "Normale", "Normal", "P3", "#d97706"),
                D("P4", "Basse", "Low", "P4", "#2563eb"),
                D("P5", "Planifiable", "Deferrable", "P5", "#6b7280"),
            ),
        ),
        LookupDomain(
            "ppe",
            _("Équipements de protection individuelle"),
            (),
            _ranked(
                D("GANTS", "Gants de protection", "Protective gloves"),
                D("LUNETTES", "Lunettes de sécurité", "Safety glasses"),
                D("CASQUE", "Casque", "Helmet"),
                D("CHAUSSURES", "Chaussures de sécurité", "Safety shoes"),
                D("AUDITIF", "Protection auditive", "Hearing protection"),
            ),
        ),
        LookupDomain(
            "hazard",
            _("Risques"),
            (),
            _ranked(
                D("ECRASEMENT", "Écrasement", "Crushing"),
                D("COUPURE", "Coupure", "Cut"),
                D("ELECTRIQUE", "Électrique", "Electrical"),
                D("CHUTE", "Chute", "Fall"),
                D("BRULURE", "Brûlure", "Burn"),
                D("BRUIT", "Bruit", "Noise"),
                D("CHIMIQUE", "Chimique", "Chemical"),
                D("PROJECTION", "Projection", "Projection"),
                D("HAPPEMENT", "Happement", "Entanglement"),
            ),
        ),
        LookupDomain(
            "tool",
            _("Outillage"),
            (),
            _ranked(
                D("CLE_DYN", "Clé dynamométrique", "Torque wrench"),
                D("MULTIMETRE", "Multimètre", "Multimeter"),
                D("CAMERA_TH", "Caméra thermique", "Thermal camera"),
                D("NACELLE", "Nacelle élévatrice", "Aerial work platform"),
            ),
        ),
        LookupDomain(
            "measure_type",
            _("Types de mesure"),
            (),
            _ranked(
                D("TEMP", "Température", "Temperature"),
                D("VIB", "Vibration", "Vibration"),
                D("PRESS", "Pression", "Pressure"),
                D("COURANT", "Courant électrique", "Electric current"),
            ),
        ),
        LookupDomain(
            "removal_reason",
            _("Motifs de dépose"),
            (),
            _ranked(
                D("USURE", "Usure", "Wear"),
                D("CASSE", "Casse", "Breakage"),
                D("PREVENTIF", "Remplacement préventif", "Preventive replacement"),
                D("AMELIORATION", "Amélioration", "Improvement"),
            ),
        ),
        LookupDomain(
            "scrap_reason",
            _("Motifs de mise au rebut"),
            (),
            _ranked(
                D("HORS_USAGE", "Hors d'usage", "Worn out"),
                D("OBSOLETE", "Obsolète", "Obsolete"),
                D("NON_REPARABLE", "Non réparable", "Beyond repair"),
            ),
        ),
        # Bloc 1 (2026-11-17) : ce que le demandeur observe, sans coder la défaillance.
        LookupDomain(
            "symptom",
            _("Symptômes"),
            (),
            _ranked(
                D("FUITE", "Fuite", "Leak"),
                D("BRUIT", "Bruit anormal", "Abnormal noise"),
                D("VIBRATION", "Vibration", "Vibration"),
                D("SURCHAUFFE", "Surchauffe", "Overheating"),
                D("NE_DEMARRE_PAS", "Ne démarre pas", "Does not start"),
                D("ARRET", "S'arrête en marche", "Stops while running"),
                D("FUMEE_ODEUR", "Fumée ou odeur", "Smoke or smell"),
                D("DEFAUT_PIECE", "Défaut sur la pièce produite", "Defect on produced part"),
                D("AUTRE", "Autre", "Other"),
            ),
        ),
    )
}

DOMAIN_CHOICES = [(domain.code, domain.label) for domain in DOMAINS.values()]
