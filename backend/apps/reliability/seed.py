"""Lot 22.1 (E77) : AMDEC de démonstration, à la fin du jeu existant.

- presse PM-160 (Sfax) : AMDEC validée (révision 1) de 9 lignes sur ses composants, deux actions
  converties en plans préventifs, une action en retard ; sa révision 2 en brouillon (fréquence
  revue après la mise en place du contrôle vibratoire) ;
- moteur principal PM-160-GM01-M1 : AMDEC en brouillon, en partie notée ;
- type de composant « Moteur » (MOT) : AMDEC générique validée.
Rejouable : rien n'est refait s'il existe déjà une AMDEC."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset, AssetClass
from apps.core.models import Organisation, User
from apps.people.models import Employee
from apps.reliability.models import Fmea
from apps.reliability.services import conversion, fmeas
from apps.reliability.services import grid as grids
from apps.work.models import FailureCode

# (fonction, code du mode, mode, effet, cause, détection, G, F, D, action, G', F', D')
PRESS_LINES = [
    (
        "Moteur principal : entraîner le volant",
        "ELE-MOT",
        "Échauffement du moteur",
        "Arrêt de la presse, perte de production",
        "Ventilation encrassée par les poussières de découpe",
        "Sonde thermique (alarme)",
        3,
        3,
        2,
        "Nettoyer la ventilation et contrôler l'échauffement tous les mois",
        3,
        2,
        2,
    ),
    (
        "Roulements du volant : guider la rotation",
        "MEC-VIB",
        "Roulement dégradé (écaillage)",
        "Vibrations, risque de grippage du volant",
        "Graissage insuffisant",
        "Ronde opérateur (bruit)",
        4,
        3,
        3,
        "Analyse vibratoire trimestrielle des roulements du volant",
        4,
        2,
        1,
    ),
    (
        "Réducteur du volant : transmettre le couple",
        "MEC-FUI",
        "Fuite d'huile au joint de sortie",
        "Baisse du niveau, usure accélérée des engrenages",
        "Joint à lèvre durci",
        "Ronde hebdomadaire",
        2,
        3,
        2,
        "Contrôler le niveau et l'état du joint à chaque visite mensuelle",
        None,
        None,
        None,
    ),
    (
        "Réducteur du volant : transmettre le couple",
        "MEC-BLQ",
        "Grippage du réducteur",
        "Arrêt long (> 2 jours), remplacement du réducteur",
        "Huile dégradée non vidangée",
        "Aucun signe avant défaillance",
        4,
        2,
        4,
        "Vidange et analyse d'huile semestrielles",
        4,
        1,
        2,
    ),
    (
        "Variateur : piloter la vitesse du moteur",
        "ELE-DIS",
        "Disjonction du variateur",
        "Arrêt de la presse",
        "Surchauffe de l'armoire (filtre colmaté)",
        "Défaut affiché",
        2,
        2,
        1,
        "",
        None,
        None,
        None,
    ),
    (
        "Automate : commander le cycle",
        "AUT-API",
        "Perte du programme",
        "Arrêt, redémarrage impossible sans le programme",
        "Pile de sauvegarde épuisée",
        "Aucun signe",
        3,
        1,
        4,
        "Remplacer la pile de sauvegarde tous les 2 ans et archiver le programme",
        3,
        1,
        1,
    ),
    (
        "Automate : commander le cycle",
        "AUT-CAP",
        "Capteur de point mort haut défaillant",
        "Cycle bloqué ou double frappe (risque sécurité)",
        "Choc, desserrage du support",
        "Contrôle au démarrage",
        4,
        2,
        2,
        "Vérifier la fixation et le réglage du capteur à chaque visite",
        4,
        1,
        2,
    ),
    (
        "Circuit hydraulique du coussin : amortir",
        "HYD-PRE",
        "Perte de pression du coussin",
        "Pièces mal embouties, rebut",
        "Clapet de maintien usé",
        "Manomètre (lecture opérateur)",
        3,
        2,
        2,
        "Relever la pression du coussin à chaque prise de poste",
        None,
        None,
        None,
    ),
    (
        "Embrayage-frein : arrêter le coulisseau",
        "MEC-BLQ",
        "Usure des garnitures de frein",
        "Allongement de l'angle d'arrêt (sécurité)",
        "Usure normale",
        "Mesure de l'angle d'arrêt",
        4,
        2,
        2,
        "Mesurer l'angle d'arrêt tous les mois (contrôle réglementaire)",
        None,
        None,
        None,
    ),
]

MOTOR_LINES = [
    (
        "Transformer l'énergie électrique",
        "ELE-MOT",
        "Bobinage en court-circuit",
        "Arrêt de la machine",
        "Isolement dégradé (humidité, échauffement)",
        "Mesure d'isolement",
        3,
        2,
        3,
        "Mesure d'isolement annuelle",
    ),
    (
        "Transformer l'énergie électrique",
        "MEC-VIB",
        "Roulement dégradé",
        "Vibrations, bruit",
        "Graissage insuffisant ou excessif",
        "Ronde (bruit, température)",
        2,
        3,
        2,
        "Graissage selon la plaque et contrôle vibratoire",
    ),
    (
        "Refroidir le moteur",
        "UTI-REF",
        "Ventilateur cassé ou bouché",
        "Échauffement, déclenchement thermique",
        "Corps étranger",
        "Sonde thermique",
        2,
        2,
        1,
        "",
    ),
    (
        "Transmettre le couple",
        "MEC-BLQ",
        "Clavette cisaillée",
        "Perte d'entraînement",
        "Surcharge, à-coups",
        "Aucun signe",
        3,
        1,
        4,
        "Contrôler l'accouplement à chaque visite annuelle",
    ),
]


def _code(org, code):
    return FailureCode.objects.filter(organisation=org, code=code, level="PROBLEM").first()


def seed_reliability(org: Organisation) -> str:
    if Fmea.objects.filter(organisation=org).exists():
        return "AMDEC : déjà présentes"
    with transaction.atomic():
        return _seed(org)


def _seed(org: Organisation) -> str:
    user = (
        User.objects.filter(organisation=org, email="methodes@demo.gmao").first()
        or User.objects.filter(organisation=org, email="responsable@demo.gmao").first()
    )
    press = Asset.objects.filter(site__organisation=org, code="PM-160").first()
    if user is None or press is None:
        return "AMDEC : presse PM-160 absente"
    grids.for_organisation(org)
    today = timezone.localdate()
    owners = list(
        Employee.objects.filter(organisation=org, site=press.site).order_by("employee_number")[:3]
    ) or [None]
    count = 0

    fmea = fmeas.create(
        user=user,
        title="Presse mécanique 160 t",
        asset=press,
        team="Méthodes, maintenance mécanique et électrique, chef d'équipe production",
        analysed_on=today - timedelta(days=75),
    )
    lines = []
    for row in PRESS_LINES:
        (function, code, mode, effect, cause, detection, g, f, d, action, *_after) = row
        lines.append(
            fmeas.save_line(
                fmea,
                user=user,
                function=function,
                failure_code=_code(org, code),
                failure_mode=mode,
                effect=effect,
                cause=cause,
                detection_means=detection,
                severity=g,
                occurrence=f,
                detection=d,
                recommended_action=action,
            )
        )
    fmeas.validate(fmea, user=user)
    for index, (line, row) in enumerate(zip(lines, PRESS_LINES, strict=True)):
        if not line.recommended_action:
            continue
        g_after, f_after, d_after = row[10:13]
        due = today + timedelta(days=20 + 15 * index)
        status = "IN_PROGRESS" if index % 3 == 0 else "TODO"
        if index == 2:
            due = today - timedelta(days=12)  # action en retard
            status = "TODO"
        fmeas.save_line(
            fmea,
            user=user,
            line=line,
            action_owner=owners[index % len(owners)],
            action_due_on=due,
            action_status=status,
            severity_after=g_after,
            occurrence_after=f_after,
            detection_after=d_after,
        )
    conversion.to_pm_plan(lines[1], user=user, interval_value=3, interval_unit="MONTH")
    conversion.to_pm_plan(lines[3], user=user, interval_value=6, interval_unit="MONTH")
    count += 1

    # Révision 2 en brouillon : fréquence revue après le contrôle vibratoire.
    draft = fmeas.new_revision(fmea, user=user)
    revised = draft.lines.get(sequence=2)
    fmeas.save_line(draft, user=user, line=revised, occurrence=2)
    fmeas.update(draft, user=user, notes="Révision après 6 mois de contrôle vibratoire.")
    count += 1

    motor = Asset.objects.filter(site__organisation=org, code="PM-160-GM01-M1").first()
    if motor is not None:
        own = fmeas.create(user=user, title="Moteur principal de la PM-160", asset=motor)
        for function, code, mode, effect, cause, detection, g, f, d, action in MOTOR_LINES[:3]:
            fmeas.save_line(
                own,
                user=user,
                function=function,
                failure_code=_code(org, code),
                failure_mode=mode,
                effect=effect,
                cause=cause,
                detection_means=detection,
                severity=g,
                occurrence=f if code != "UTI-REF" else None,
                detection=d,
                recommended_action=action,
            )
        count += 1

    motor_type = AssetClass.objects.filter(organisation=org, code="MOT").first()
    if motor_type is not None:
        generic = fmeas.create(
            user=user,
            title="Moteurs asynchrones (AMDEC type)",
            asset_class=motor_type,
            team="Méthodes, maintenance électrique",
            analysed_on=today - timedelta(days=120),
        )
        for function, code, mode, effect, cause, detection, g, f, d, action in MOTOR_LINES:
            fmeas.save_line(
                generic,
                user=user,
                function=function,
                failure_code=_code(org, code),
                failure_mode=mode,
                effect=effect,
                cause=cause,
                detection_means=detection,
                severity=g,
                occurrence=f,
                detection=d,
                recommended_action=action,
            )
        fmeas.validate(generic, user=user)
        count += 1
    return f"AMDEC : {count} (presse PM-160 rév. 1 et 2, moteur, type Moteur)"
