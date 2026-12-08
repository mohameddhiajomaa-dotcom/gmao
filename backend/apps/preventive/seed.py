"""Gammes et plans préventifs de démonstration (lot 16.1).

Vingt gammes actives (presses, robots, convoyeurs, centres d'usinage, compresseurs, fours,
cabines, armoires électriques…) avec leurs tâches, quelques kits de lubrifiants ; un plan par
machine en service (deux pour les machines critiques A), calendaires ou sur compteur d'heures ;
échéances étalées sur six semaines ; la génération tourne une fois. Les OT préventifs historiques
sur 18 mois sont au lot 16.2. Idempotent ; aucun e-mail."""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset, AssetStatus, Meter
from apps.core.models import LookupValue, Organisation
from apps.core.services.notifications import suppressed
from apps.inventory.models import Item
from apps.people.models import Team, Trade
from apps.preventive.models import JobPlan, PMPlan
from apps.preventive.services import generation, job_plans, plans

D = Decimal
# (code, nom, préfixes de machines, LOTO, déclencheur, tâches (description, heures, métier, type))
# déclencheur : ("TIME", valeur, unité) ou ("METER", heures)
JOB_PLANS = (
    (
        "GM-PRS-M",
        "Visite mensuelle presse",
        ("PR", "PM"),
        True,
        ("TIME", 1, "MONTH"),
        (
            ("Contrôler le niveau et la température de l'huile hydraulique", "0.5", "HYD", "CHECK"),
            ("Mesurer la pression du circuit principal (bar)", "0.5", "HYD", "MEASURE"),
            ("Vérifier les sécurités barrières immatérielles", "0.5", "ELE", "CHECK"),
            ("Graisser les glissières du coulisseau", "0.5", "MEC", "CHECK"),
        ),
        ("Graisse lithium EP2 cartouche 400 g", "2"),
    ),
    (
        "GM-PRS-A",
        "Révision annuelle presse",
        ("PR", "PM"),
        True,
        ("TIME", 1, "YEAR"),
        (
            ("Contrôler le parallélisme du coulisseau", "2", "MEC", "MEASURE"),
            ("Remplacer les filtres hydrauliques", "1.5", "HYD", "CHECK"),
            ("Serrage et thermographie de l'armoire", "1", "ELE", "CHECK"),
        ),
        ("Huile hydraulique HM 46", "20"),
    ),
    (
        "GM-HYD",
        "Centrale hydraulique toutes les 500 h",
        ("PR",),
        False,
        ("METER", 500),
        (
            ("Analyser un échantillon d'huile", "0.5", "HYD", "TEXT"),
            ("Contrôler le colmatage des filtres", "0.5", "HYD", "CHECK"),
        ),
        None,
    ),
    (
        "GM-ROB-T",
        "Visite trimestrielle robot",
        ("RS",),
        True,
        ("TIME", 3, "MONTH"),
        (
            ("Contrôler les jeux des axes 1 à 6", "1", "AUT", "CHECK"),
            ("Sauvegarder le programme du contrôleur", "0.5", "AUT", "CHECK"),
            ("Vérifier les câbles du faisceau", "0.5", "ELE", "CHECK"),
        ),
        None,
    ),
    (
        "GM-ROB-A",
        "Révision annuelle robot",
        ("RS",),
        True,
        ("TIME", 1, "YEAR"),
        (
            ("Vidanger les réducteurs des axes", "3", "MEC", "CHECK"),
            ("Remplacer les batteries de sauvegarde codeurs", "0.5", "AUT", "CHECK"),
        ),
        ("Huile de réducteur CLP 220", "4"),
    ),
    (
        "GM-SOU",
        "Torche et poste de soudage",
        ("RS",),
        False,
        ("TIME", 1, "MONTH"),
        (
            ("Nettoyer et contrôler la torche", "0.5", "MEC", "CHECK"),
            ("Mesurer le débit de gaz (l/min)", "0.25", "MEC", "MEASURE"),
        ),
        None,
    ),
    (
        "GM-CNV",
        "Visite mensuelle convoyeur",
        ("CV",),
        False,
        ("TIME", 1, "MONTH"),
        (
            ("Contrôler la tension et l'usure de la bande", "0.5", "MEC", "CHECK"),
            ("Graisser les paliers", "0.5", "MEC", "CHECK"),
        ),
        ("Graisse lithium EP2 cartouche 400 g", "1"),
    ),
    (
        "GM-RED",
        "Réducteur : contrôle semestriel",
        ("CV",),
        False,
        ("TIME", 6, "MONTH"),
        (
            ("Contrôler le niveau d'huile du réducteur", "0.25", "MEC", "CHECK"),
            ("Mesurer les vibrations (mm/s)", "0.5", "MEC", "MEASURE"),
        ),
        None,
    ),
    (
        "GM-USI",
        "Visite mensuelle centre d'usinage",
        ("CU",),
        True,
        ("TIME", 1, "MONTH"),
        (
            ("Contrôler la concentration du liquide de coupe (%)", "0.25", "MEC", "MEASURE"),
            ("Nettoyer les filtres et le bac à copeaux", "1", "MEC", "CHECK"),
            ("Contrôler le graissage centralisé", "0.25", "MEC", "CHECK"),
        ),
        ("Huile de coupe soluble", "5"),
    ),
    (
        "GM-BRO",
        "Broche toutes les 2 000 h",
        ("CU",),
        True,
        ("METER", 2000),
        (
            ("Mesurer le faux-rond de la broche (µm)", "1", "MEC", "MEASURE"),
            ("Graisser les roulements de broche", "1", "MEC", "CHECK"),
        ),
        ("Graisse pour roulements de broche 400 g", "1"),
    ),
    (
        "GM-CMP",
        "Compresseur toutes les 500 h",
        ("CP",),
        True,
        ("METER", 500),
        (
            ("Purger les condensats", "0.25", "UTI", "CHECK"),
            ("Remplacer le filtre à air", "0.5", "UTI", "CHECK"),
            ("Contrôler le niveau d'huile", "0.25", "UTI", "CHECK"),
        ),
        ("Huile compresseur ISO VG 46", "2"),
    ),
    (
        "GM-SEC",
        "Sécheur d'air : visite semestrielle",
        ("CP",),
        False,
        ("TIME", 6, "MONTH"),
        (
            ("Mesurer le point de rosée (°C)", "0.5", "UTI", "MEASURE"),
            ("Nettoyer le condenseur", "1", "UTI", "CHECK"),
        ),
        None,
    ),
    (
        "GM-FOU",
        "Four : visite trimestrielle",
        ("FO",),
        True,
        ("TIME", 3, "MONTH"),
        (
            ("Contrôler les résistances et thermocouples", "1", "ELE", "CHECK"),
            ("Vérifier l'étanchéité des portes", "0.5", "MEC", "CHECK"),
        ),
        None,
    ),
    (
        "GM-BRU",
        "Brûleur : contrôle annuel de combustion",
        ("FO",),
        True,
        ("TIME", 1, "YEAR"),
        (
            ("Analyser les fumées (CO ppm)", "1", "UTI", "MEASURE"),
            ("Nettoyer la tête de combustion", "1", "UTI", "CHECK"),
        ),
        None,
    ),
    (
        "GM-CAB",
        "Cabine : visite mensuelle",
        ("CB",),
        False,
        ("TIME", 1, "MONTH"),
        (
            ("Remplacer les filtres d'extraction", "1", "UTI", "CHECK"),
            ("Contrôler la dépression de la cabine (Pa)", "0.25", "UTI", "MEASURE"),
        ),
        None,
    ),
    (
        "GM-ELE",
        "Armoire électrique : thermographie annuelle",
        (),
        True,
        ("TIME", 1, "YEAR"),
        (
            ("Thermographie des borniers et contacteurs", "1", "ELE", "CHECK"),
            ("Contrôler les arrêts d'urgence", "0.5", "ELE", "CHECK"),
        ),
        None,
    ),
    (
        "GM-REG",
        "Contrôle réglementaire de sécurité",
        (),
        False,
        ("TIME", 1, "YEAR"),
        (
            ("Vérifier les protecteurs et carters", "0.5", "MEC", "CHECK"),
            ("Contrôler la signalisation de sécurité", "0.25", "MEC", "CHECK"),
        ),
        None,
    ),
    (
        "GM-GRA",
        "Graissage général",
        (),
        False,
        ("TIME", 2, "WEEK"),
        (("Graisser les points de la carte de graissage", "0.5", "MEC", "CHECK"),),
        ("Graisse lithium EP2 cartouche 400 g", "1"),
    ),
    (
        "GM-VIB",
        "Analyse vibratoire trimestrielle",
        (),
        False,
        ("TIME", 3, "MONTH"),
        (("Mesurer les vibrations des paliers moteurs (mm/s)", "0.5", "MEC", "MEASURE"),),
        None,
    ),
    (
        "GM-NET",
        "Nettoyage technique mensuel",
        (),
        False,
        ("TIME", 1, "MONTH"),
        (("Nettoyer la machine et son environnement", "1", "MEC", "CHECK"),),
        None,
    ),
)
GENERIC = ("GM-GRA", "GM-NET", "GM-VIB")


def _summary(org) -> str:
    count = JobPlan.objects.filter(organisation=org).count()
    plan_count = PMPlan.objects.filter(site__organisation=org).count()
    return f"préventif : {count} gammes, {plan_count} plans préventifs"


def _job_plans(org) -> dict[str, JobPlan]:
    trades = {trade.code: trade for trade in Trade.objects.filter(organisation=org)}
    rows = {}
    for code, name, _prefixes, loto, _trigger, tasks, kit in JOB_PLANS:
        parts = []
        if kit:
            item = Item.objects.filter(organisation=org, name=kit[0]).first()
            if item is not None:
                parts = [{"item": item, "quantity": D(kit[1])}]
        plan = job_plans.save_job_plan(
            JobPlan(
                organisation=org,
                code=code,
                name=name,
                requires_loto=loto,
                safety_instructions=(
                    "Consigner les énergies avant toute intervention." if loto else ""
                ),
            ),
            tasks=[
                {
                    "description": text,
                    "duration_hours": D(hours),
                    "trade": trades.get(trade),
                    "result_type": kind,
                }
                for text, hours, trade, kind in tasks
            ],
            parts=parts,
            skills=[],
        )
        rows[code] = job_plans.activate(plan)
    return rows


@transaction.atomic
def seed_preventive(org: Organisation) -> str:
    if JobPlan.all_objects.filter(organisation=org).exists():
        return _summary(org)
    today = timezone.localdate()
    with suppressed():
        gammes = _job_plans(org)
        types = {
            value.system_category: value
            for value in LookupValue.objects.filter(organisation=org, domain="wo_type")
        }
        teams = {team.site.code: team for team in Team.objects.filter(site__organisation=org)}
        by_prefix: dict[str, list[str]] = {}
        triggers = {row[0]: row[4] for row in JOB_PLANS}
        for code, _name, prefixes, *_rest in JOB_PLANS:
            for prefix in prefixes:
                by_prefix.setdefault(prefix, []).append(code)
        machines = (
            Asset.objects.filter(site__organisation=org, node_type="MACHINE")
            .exclude(status=AssetStatus.DECOMMISSIONED)
            .select_related("site")
            .order_by("code")
        )
        for index, machine in enumerate(machines):
            prefix = machine.code.split("-")[0]
            codes = by_prefix.get(prefix) or [GENERIC[index % len(GENERIC)]]
            chosen = codes[:2] if machine.criticality == "A" else codes[:1]
            if machine.criticality == "A":
                chosen = [*chosen, "GM-ELE"]
            for rank, code in enumerate(chosen):
                kind, value, *unit = triggers[code]
                if kind == "METER":
                    meter = Meter.objects.filter(asset=machine, meter_type="RUNNING_HOURS").first()
                    if meter is None:
                        continue
                    interval = D(value)
                    done = D((index * 137 + rank * 59) % int(value))
                    trigger = {
                        "trigger_type": "METER",
                        "meter": meter,
                        "meter_interval": interval,
                        "last_meter_value": max(D(0), D(meter.current_value or 0) - done),
                    }
                    wo_type = types.get("PREVENTIVE_CONDITION") or types["PREVENTIVE_TIME"]
                else:
                    trigger = {
                        "trigger_type": "TIME",
                        "interval_value": value,
                        "interval_unit": unit[0],
                        "schedule_mode": "FIXED",
                        "anchor_date": today + timedelta(days=(index * 5 + rank * 11) % 42),
                    }
                    wo_type = types["PREVENTIVE_TIME"]
                plans.save_plan(
                    PMPlan(
                        site=machine.site,
                        code=f"PM-{machine.code}-{rank + 1}",
                        name=f"{gammes[code].name} · {machine.code}",
                        job_plan=gammes[code],
                        asset=machine,
                        wo_type=wo_type,
                        team=teams.get(machine.site.code),
                        lead_time_days=7,
                    ),
                    triggers=[trigger],
                )
        generation.generate_due(today)
    return _summary(org)
