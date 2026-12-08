"""Bloc 1 (2026-11-17) : synonymes des modes de défaillance, symptômes des DI de démonstration,
trois défaillances d'historique « à classer » avec le constat du technicien. Idempotent."""

from django.db import transaction

from apps.core.models import LookupValue, Organisation
from apps.work.models import BaseState, FailureCode, WorkOrder, WorkRequest
from apps.work.services.failures import clean_synonyms

FLAG = "demo_failures"
SYNONYMS = {
    "MEC-FUI": [
        "Fuite d'huile",
        "Dégagement d'huile",
        "Échappement d'huile",
        "Perte d'huile",
        "Suintement de graisse",
    ],
    "MEC-VIB": ["Ça vibre", "Tremblement", "Balourd"],
    "MEC-BLQ": ["Grippé", "Coincé", "Ne tourne plus"],
    "ELE-DIS": ["Disjoncteur sauté", "Ça disjoncte", "Plus de courant"],
    "ELE-MOT": ["Moteur grillé", "Moteur chauffe", "Moteur HS"],
    "HYD-FUI": ["Fuite de vérin", "Flexible percé", "Fuite d'air"],
    "HYD-PRE": ["Pas de pression", "Pression qui chute"],
    "AUT-CAP": ["Détecteur HS", "Capteur ne détecte plus", "Cellule défaillante"],
    "UTI-EAU": ["Fuite de refroidissement", "Eau au sol"],
}
# Mots du titre de la DI → symptôme (le premier qui correspond).
SYMPTOMS = (
    (("fuite", "huile", "eau"), "FUITE"),
    (("bruit", "cogne", "grince", "cognement"), "BRUIT"),
    (("vibr",), "VIBRATION"),
    (("chauff", "temp"), "SURCHAUFFE"),
    (("démarre", "demarre"), "NE_DEMARRE_PAS"),
    (("arrêt", "arrete", "s'arrête", "bloqu"), "ARRET"),
    (("fumée", "odeur", "brûl"), "FUMEE_ODEUR"),
)
OBSERVED = (
    "Dégagement d'huile au pied du vérin",
    "Bruit métallique intermittent côté réducteur",
    "Capteur de fin de course encrassé, détection aléatoire",
)


def _summary(org) -> str:
    pending = WorkOrder.objects.filter(organisation=org, failure_to_classify=True).count()
    symptoms = WorkRequest.objects.filter(organisation=org, symptom__isnull=False).count()
    return f"défaillances : {pending} à classer, {symptoms} DI avec symptôme"


@transaction.atomic
def seed_failures(org: Organisation) -> str:
    if (org.settings or {}).get(FLAG):
        return _summary(org)
    for code, words in SYNONYMS.items():
        mode = FailureCode.objects.filter(organisation=org, code=code).first()
        if mode is not None:
            mode.synonyms = clean_synonyms([*mode.synonyms, *words])
            mode.save(update_fields=["synonyms", "updated_at"])
    symptoms = {
        row.code: row for row in LookupValue.objects.filter(organisation=org, domain="symptom")
    }
    # Une mise à jour par symptôme, par identifiants : un filtre par jointure DI → OT, ligne par
    # ligne, coûtait plusieurs secondes chacune sur une base aux statistiques périmées.
    groups: dict[str, tuple[list, list]] = {}
    rows = WorkRequest.objects.filter(organisation=org, symptom__isnull=True).values_list(
        "pk", "title", "work_order_id"
    )
    for pk, title, work_order_id in rows:
        lowered = title.lower()
        code = next(
            (value for words, value in SYMPTOMS if any(w in lowered for w in words)), "AUTRE"
        )
        requests, orders = groups.setdefault(code, ([], []))
        requests.append(pk)
        if work_order_id is not None:
            orders.append(work_order_id)
    for code, (requests, orders) in groups.items():
        WorkRequest.objects.filter(pk__in=requests).update(symptom=symptoms.get(code))
        WorkOrder.objects.filter(pk__in=orders).update(symptom=symptoms.get(code))
    closed = WorkOrder.objects.filter(
        organisation=org,
        base_state=BaseState.CLOSED,
        wo_type__system_category="CORRECTIVE",
        failure_problem__isnull=False,
    ).order_by("-actual_end", "code")[: len(OBSERVED)]
    for order, observed in zip(list(closed), OBSERVED, strict=False):
        WorkOrder.objects.filter(pk=order.pk).update(
            failure_problem=None,
            failure_cause=None,
            failure_remedy=None,
            failure_to_classify=True,
            failure_observed=observed,
        )
    org.settings = {**(org.settings or {}), FLAG: True}
    org.save(update_fields=["settings"])
    return _summary(org)
