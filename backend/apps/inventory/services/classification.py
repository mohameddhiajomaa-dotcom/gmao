"""Classification multicritère des articles (lot 11.1) : note pondérée par AHP, classes
d'importance, XYZ, FSN, segments et politique d'approvisionnement proposée."""

import statistics
from bisect import bisect_right
from collections import defaultdict
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common import ahp
from apps.common.exceptions import BusinessRuleError
from apps.common.tree import SEPARATOR
from apps.inventory.models import (
    Item,
    ItemClassification,
    ItemEquivalence,
    ItemScoring,
    MovementType,
    StockMovement,
)
from apps.inventory.models.items import StockPolicy, SupplyPolicy

CRITERIA = (
    "VALUE",
    "CRITICALITY",
    "ASSET_CRITICALITY",
    "LEAD_TIME",
    "SUPPLY_RISK",
    "SUBSTITUTABILITY",
)
PAIRS = ahp.pairs(CRITERIA)


def current_scoring(organisation) -> ItemScoring:
    """Pondération de l'organisation ; créée à égalité au premier accès."""
    scoring, _created = ItemScoring.objects.get_or_create(
        organisation=organisation,
        defaults={
            "comparisons": ahp.normalize({}, CRITERIA),
            "weights": ahp.evaluate({}, CRITERIA)["weights"],
            "consistency_ratio": Decimal(0),
        },
    )
    return scoring


def evaluate(comparisons: dict | None) -> dict:
    return ahp.evaluate(comparisons, CRITERIA)


@transaction.atomic
def save_scoring(organisation, comparisons: dict, *, user) -> ItemScoring:
    """Enregistre les comparaisons et leurs poids ; refusé (rien ne change) si incohérent."""
    values = ahp.normalize(comparisons, CRITERIA)
    result = ahp.evaluate(values, CRITERIA)
    if not result["consistent"]:
        raise BusinessRuleError(
            _("Comparaisons incohérentes (ratio %(ratio)s > 0,10) : revoyez-les.")
            % {"ratio": f"{result['consistency_ratio']:.2f}"},
            code="inconsistent",
        )
    scoring = ItemScoring.objects.select_for_update().get(pk=current_scoring(organisation).pk)
    scoring.comparisons = values
    scoring.weights = result["weights"]
    scoring.consistency_ratio = Decimal(str(result["consistency_ratio"]))
    scoring.updated_by = user
    scoring.save()
    return scoring


# Classification (tâche 2)

ZERO = Decimal(0)
ONE = Decimal(1)
FOUR_PLACES = Decimal("0.0001")
MONTHS = 12
DEFAULT_SETTINGS = {
    "a_share": Decimal(20),  # % des articles en classe A
    "b_share": Decimal(30),  # % suivants en classe B ; le reste en C
    "x_max": Decimal("0.5"),  # coefficient de variation maximal d'une demande régulière
    "y_max": Decimal("1.0"),  # … d'une demande variable ; au-delà : erratique
    "fast_months": 6,  # mois avec consommation (sur 12) d'un article rapide
}
CRITICALITY_SCORE = {"VITAL": ONE, "IMPORTANT": Decimal("0.6"), "STANDARD": Decimal("0.2")}
STRATEGIC_BONUS = Decimal("0.2")
ASSET_SCORE = {"A": ONE, "B": Decimal("0.6"), "C": Decimal("0.2")}
ASSET_RANK = {"A": 3, "B": 2, "C": 1}
SUPPLY_RISK_SCORE = {0: ONE, 1: Decimal("0.8"), 2: Decimal("0.4")}
SUPPLY_RISK_FLOOR = Decimal("0.1")  # trois fournisseurs et plus
SUBSTITUTION_SCORE = {"NONE": ONE, "PARTIAL": Decimal("0.5"), "TOTAL": ZERO}
SUBSTITUTION_RANK = {"NONE": 0, "PARTIAL": 1, "TOTAL": 2}
CORRECTIVE = "CORRECTIVE"


def _q4(value) -> Decimal:
    return Decimal(value).quantize(FOUR_PLACES, rounding=ROUND_HALF_UP)


def _round(value: Decimal) -> int:
    return int(value.quantize(ONE, rounding=ROUND_HALF_UP))


def class_settings(organisation) -> dict:
    """Seuils de l'organisation (`settings["item_classes"]`), sinon ceux par défaut."""
    custom = (organisation.settings or {}).get("item_classes") or {}
    result = dict(DEFAULT_SETTINGS)
    for key, default in DEFAULT_SETTINGS.items():
        if key in custom:
            result[key] = type(default)(str(custom[key]))
    return result


def window(today: date) -> list[date]:
    """Premiers jours des 12 mois complets qui précèdent le mois de `today`, le plus ancien
    d'abord (le mois en cours, incomplet, n'est pas analysé)."""
    year, month = today.year, today.month
    months = []
    for _index in range(MONTHS):
        month -= 1
        if month == 0:
            year, month = year - 1, 12
        months.append(date(year, month, 1))
    return months[::-1]


def _aware(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


def _consumption(organisation, months: list[date]) -> dict:
    """Consommation mensuelle (sorties − retours), valeur consommée et part sortie pour des OT
    planifiés (tout type d'OT sauf le correctif), par article."""
    index = {(month.year, month.month): position for position, month in enumerate(months)}
    last = months[-1]
    end = date(last.year + (last.month == 12), last.month % 12 + 1, 1)
    rows = StockMovement.objects.filter(
        item_stock__item__organisation=organisation,
        movement_type__in=[MovementType.ISSUE, MovementType.RETURN],
        performed_at__gte=_aware(months[0]),
        performed_at__lt=_aware(end),
    ).values_list(
        "item_stock__item_id",
        "movement_type",
        "quantity",
        "total_cost",
        "performed_at",
        "work_order_id",
        "work_order__wo_type__system_category",
    )
    result: dict = defaultdict(
        lambda: {"monthly": [ZERO] * MONTHS, "cost": ZERO, "issued": ZERO, "planned": ZERO}
    )
    for item_id, kind, quantity, cost, moment, work_order_id, category in rows:
        local = timezone.localtime(moment)
        row = result[item_id]
        row["monthly"][index[(local.year, local.month)]] -= quantity
        row["cost"] -= cost
        if kind == MovementType.ISSUE:
            row["issued"] -= quantity
            if work_order_id is not None and category != CORRECTIVE:
                row["planned"] -= quantity
    return result


def _root(path: str) -> UUID | None:
    return UUID(path.split(SEPARATOR)[0]) if path else None


def _asset_criticality(organisation) -> dict:
    """Criticité la plus haute des machines qui utilisent l'article (ligne de nomenclature ou
    pièce de remplacement) : celle du nœud ou de sa machine (racine de l'arbre)."""
    from apps.assets.models import Asset, BomLine

    used = list(
        BomLine.objects.filter(
            item__organisation=organisation, asset__deleted_at__isnull=True
        ).values_list("item_id", "asset__criticality", "asset__path")
    )
    used += list(
        Asset.objects.filter(spare_item__organisation=organisation).values_list(
            "spare_item_id", "criticality", "path"
        )
    )
    root_ids = {_root(path) for _item, _criticality, path in used if path}
    roots = dict(Asset.all_objects.filter(pk__in=root_ids).values_list("pk", "criticality"))
    best: dict = {}
    for item_id, criticality, path in used:
        for level in (criticality, roots.get(_root(path))):
            if level in ASSET_RANK and ASSET_RANK[level] > ASSET_RANK.get(best.get(item_id), 0):
                best[item_id] = level
    return best


def _suppliers(organisation) -> dict:
    """Fournisseurs actifs non bloqués de chaque article et délai du principal (rang 1, sinon
    le mieux classé) : délai de la condition, sinon délai total du tiers."""
    from apps.core.models.companies import CompanyStatus
    from apps.purchasing.models import SupplierItem

    rows = (
        SupplierItem.objects.filter(
            item__organisation=organisation,
            is_active=True,
            supplier__deleted_at__isnull=True,
        )
        .exclude(supplier__status=CompanyStatus.BLOCKED)
        .order_by("item_id", "preference_rank", "supplier__name")
        .values_list("item_id", "lead_time_days", "supplier__total_lead_time_days")
    )
    result: dict = {}
    for item_id, lead, total in rows:
        if item_id not in result:
            result[item_id] = {"count": 0, "lead": lead if lead is not None else total}
        result[item_id]["count"] += 1
    return result


def _substitutions(organisation) -> dict:
    """Meilleure équivalence de chaque article : `equivalent_item` remplace `item` ; à double
    sens, l'inverse aussi."""
    rows = ItemEquivalence.objects.filter(
        item__organisation=organisation,
        item__deleted_at__isnull=True,
        equivalent_item__deleted_at__isnull=True,
    ).values_list("item_id", "equivalent_item_id", "interchangeability", "two_way")
    best: dict = {}
    for item_id, other_id, kind, two_way in rows:
        for target in (item_id, other_id) if two_way else (item_id,):
            if SUBSTITUTION_RANK[kind] > SUBSTITUTION_RANK[best.get(target, "NONE")]:
                best[target] = kind
    return best


def criteria_values(organisation, *, today: date) -> dict:
    """Valeurs des critères de chaque article actif de l'organisation (une passe par source)."""
    months = window(today)
    consumption = _consumption(organisation, months)
    assets = _asset_criticality(organisation)
    suppliers = _suppliers(organisation)
    substitutions = _substitutions(organisation)
    empty = {"monthly": [ZERO] * MONTHS, "cost": ZERO, "issued": ZERO, "planned": ZERO}
    values = {}
    for item in Item.objects.filter(organisation=organisation).only(
        "pk", "code", "criticality", "is_strategic", "stock_policy"
    ):
        used = consumption.get(item.pk, empty)
        supply = suppliers.get(item.pk) or {"count": 0, "lead": None}
        values[item.pk] = {
            "code": item.code,
            "criticality": item.criticality,
            "is_strategic": item.is_strategic,
            "stocked": item.stock_policy == StockPolicy.STOCKED,
            "consumed_value": max(used["cost"], ZERO).quantize(Decimal("0.001")),
            "monthly": [max(value, ZERO) for value in used["monthly"]],
            "planned_share": _q4(used["planned"] / used["issued"]) if used["issued"] > 0 else ZERO,
            "asset_criticality": assets.get(item.pk),
            "lead_time_days": supply["lead"],
            "suppliers": supply["count"],
            "substitution": substitutions.get(item.pk, "NONE"),
        }
    return values


def criterion_scores(values: dict) -> dict:
    """Note de 0 à 1 de chaque critère (1 = article plus important à surveiller)."""
    amounts = sorted(row["consumed_value"] for row in values.values())
    count = len(amounts)
    longest = max((row["lead_time_days"] or 0 for row in values.values()), default=0)
    result = {}
    for key, row in values.items():
        amount = row["consumed_value"]
        value = _q4(Decimal(bisect_right(amounts, amount)) / count) if amount > 0 else ZERO
        criticality = CRITICALITY_SCORE.get(row["criticality"], ZERO)
        if row["is_strategic"]:
            criticality = min(criticality + STRATEGIC_BONUS, ONE)
        lead = row["lead_time_days"] or 0
        result[key] = {
            "VALUE": value,
            "CRITICALITY": criticality,
            "ASSET_CRITICALITY": ASSET_SCORE.get(row["asset_criticality"], ZERO),
            "LEAD_TIME": _q4(Decimal(lead) / Decimal(longest)) if longest and lead else ZERO,
            "SUPPLY_RISK": SUPPLY_RISK_SCORE.get(row["suppliers"], SUPPLY_RISK_FLOOR),
            "SUBSTITUTABILITY": SUBSTITUTION_SCORE[row["substitution"]],
        }
    return result


def score_items(values: dict, weights: dict) -> dict:
    """Note pondérée (Σ poids × note du critère) et notes des critères, par article."""
    factors = {code: Decimal(str(weights.get(code, 0))) for code in CRITERIA}
    return {
        key: (_q4(sum(factors[code] * scores[code] for code in CRITERIA)), scores)
        for key, scores in criterion_scores(values).items()
    }


def importance_classes(rows: dict, settings: dict) -> dict:
    """Classe A, B ou C par rang de note : `rows[key] = (note, valeur consommée, code)` ;
    à note égale, la plus forte valeur consommée puis le code passent devant."""
    order = sorted(rows, key=lambda key: (-rows[key][0], -rows[key][1], rows[key][2]))
    count = Decimal(len(order))
    a_end = _round(count * settings["a_share"] / 100)
    b_end = _round(count * (settings["a_share"] + settings["b_share"]) / 100)
    return {
        key: "A" if position < a_end else "B" if position < b_end else "C"
        for position, key in enumerate(order)
    }


def variation(monthly: list) -> Decimal | None:
    """Coefficient de variation de la consommation mensuelle ; aucun sans consommation."""
    months = [Decimal(value) for value in monthly]
    mean = sum(months) / len(months)
    if mean <= 0:
        return None
    return _q4(statistics.pstdev(months) / mean)


def xyz(monthly: list, settings: dict | None = None) -> str:
    settings = settings or DEFAULT_SETTINGS
    ratio = variation(monthly)
    if ratio is None:
        return "Z"
    if ratio <= settings["x_max"]:
        return "X"
    return "Y" if ratio <= settings["y_max"] else "Z"


def fsn(monthly: list, settings: dict | None = None) -> str:
    settings = settings or DEFAULT_SETTINGS
    active = sum(1 for value in monthly if Decimal(value) > 0)
    if active >= settings["fast_months"]:
        return "F"
    return "S" if active else "N"


def _stored(row: dict, months: list[date]) -> dict:
    """Valeurs des critères en JSON (montants en texte, quantités en nombres)."""
    ratio = variation(row["monthly"])
    return {
        "consumed_value": str(row["consumed_value"]),
        "monthly": [float(value) for value in row["monthly"]],
        "months": [month.isoformat() for month in months],
        "months_with_consumption": sum(1 for value in row["monthly"] if value > 0),
        "variation": None if ratio is None else float(ratio),
        "planned_share": float(row["planned_share"]),
        "criticality": row["criticality"],
        "is_strategic": row["is_strategic"],
        "stocked": row["stocked"],
        "asset_criticality": row["asset_criticality"],
        "lead_time_days": row["lead_time_days"],
        "suppliers": row["suppliers"],
        "substitution": row["substitution"],
    }


CLASSIFICATION_FIELDS = (
    "values",
    "scores",
    "score",
    "importance",
    "xyz",
    "fsn",
    "segment",
    "proposed_policy",
    "proposed_count_days",
    "reason",
    "computed_at",
)


@transaction.atomic
def classify(organisation, *, today: date | None = None) -> dict:
    """Calcule et enregistre la classification de chaque article actif ; renvoie les comptes
    par classe d'importance, régularité et fréquence."""
    today = today or timezone.localdate()
    settings = class_settings(organisation)
    months = window(today)
    values = criteria_values(organisation, today=today)
    scored = score_items(values, current_scoring(organisation).weights)
    classes = importance_classes(
        {key: (scored[key][0], row["consumed_value"], row["code"]) for key, row in values.items()},
        settings,
    )
    existing = {
        row.item_id: row for row in ItemClassification.objects.filter(item_id__in=list(values))
    }
    now = timezone.now()
    counts = {
        "items": len(values),
        "importance": dict.fromkeys("ABC", 0),
        "xyz": dict.fromkeys("XYZ", 0),
        "fsn": dict.fromkeys("FSN", 0),
    }
    created, updated = [], []
    for key, row in values.items():
        score, scores = scored[key]
        importance = classes[key]
        regularity = xyz(row["monthly"], settings)
        frequency = fsn(row["monthly"], settings)
        counts["importance"][importance] += 1
        counts["xyz"][regularity] += 1
        counts["fsn"][frequency] += 1
        policy, count_days, reason = propose(row, importance, regularity, frequency)
        fields = {
            "values": _stored(row, months),
            "scores": {code: float(value) for code, value in scores.items()},
            "score": score,
            "importance": importance,
            "xyz": regularity,
            "fsn": frequency,
            "segment": f"{importance}-{regularity}-{frequency}",
            "proposed_policy": policy,
            "proposed_count_days": count_days,
            "reason": reason,
            "computed_at": now,
        }
        current = existing.get(key)
        if current is None:
            created.append(ItemClassification(item_id=key, **fields))
            continue
        for field, value in fields.items():
            setattr(current, field, value)
        updated.append(current)
    ItemClassification.objects.bulk_create(created)
    ItemClassification.objects.bulk_update(updated, CLASSIFICATION_FIELDS, batch_size=200)
    return counts


def classify_all(*, today: date | None = None) -> int:
    """Classement mensuel de toutes les organisations (tâche du 1er du mois)."""
    from apps.core.models import Organisation

    return sum(
        classify(organisation, today=today)["items"] for organisation in Organisation.objects.all()
    )


# Politique d'approvisionnement et fréquence de comptage (tâche 3)

COUNT_DAYS = {"A": 30, "B": 90, "C": 180}
NON_MOVING_COUNT_DAYS = 365
VITAL_MAX_COUNT_DAYS = 90
DEFAULT_COUNT_DAYS = 180
MIN_COUNT_DAYS, MAX_COUNT_DAYS = 7, 730
JIT_MAX_LEAD_DAYS = 7
JIT_MIN_PLANNED_SHARE = Decimal("0.6")
UNSET = object()


def _cv(ratio) -> str:
    return "—" if ratio is None else f"{ratio:.2f}".replace(".", ",")


def policy_label(policy: str) -> str:
    """Libellé en minuscules, pour les phrases (« → point de commande »)."""
    return {
        SupplyPolicy.JUST_IN_TIME: _("juste-à-temps"),
        SupplyPolicy.CALENDAR: _("méthode calendaire"),
        SupplyPolicy.REORDER_POINT: _("point de commande"),
        SupplyPolicy.ON_DEMAND: _("à la demande"),
    }[policy]


def _proposed_policy(values: dict, importance: str, regularity: str, frequency: str):
    """Règles du plan, dans l'ordre (la première qui s'applique) ; renvoie (politique, motif)."""
    vital = values["criticality"] == "VITAL"
    cv = _cv(variation(values["monthly"]))
    months = sum(1 for value in values["monthly"] if Decimal(value) > 0)
    lead = values["lead_time_days"]
    share = Decimal(values["planned_share"])
    if not values.get("stocked", True):
        return SupplyPolicy.ON_DEMAND, _("Article non stocké")
    if frequency == "N":
        if vital:
            return SupplyPolicy.REORDER_POINT, _("Aucune consommation en 12 mois, pièce vitale")
        if values["is_strategic"]:
            return SupplyPolicy.REORDER_POINT, _(
                "Aucune consommation en 12 mois, pièce stratégique"
            )
        return SupplyPolicy.ON_DEMAND, _("Aucune consommation en 12 mois")
    if (
        not vital
        and lead  # 0 : délais du tiers non renseignés, pas un délai court
        and lead <= JIT_MAX_LEAD_DAYS
        and share >= JIT_MIN_PLANNED_SHARE
    ):
        percent = int((share * 100).quantize(ONE, rounding=ROUND_HALF_UP))
        return SupplyPolicy.JUST_IN_TIME, _(
            "%(share)s %% des sorties pour des OT planifiés, délai de %(lead)s j"
        ) % {"share": percent, "lead": lead}
    if regularity == "Z":
        if importance == "A":
            return SupplyPolicy.REORDER_POINT, _("Demande erratique (CV %(cv)s), classe A") % {
                "cv": cv
            }
        if vital:
            return SupplyPolicy.REORDER_POINT, _("Demande erratique (CV %(cv)s), pièce vitale") % {
                "cv": cv
            }
        return SupplyPolicy.ON_DEMAND, _("Demande erratique (CV %(cv)s)") % {"cv": cv}
    if regularity == "X" and frequency == "F":
        return SupplyPolicy.CALENDAR, _(
            "Demande régulière (CV %(cv)s) et fréquente (%(months)s mois sur 12)"
        ) % {"cv": cv, "months": months}
    if regularity == "X":
        why = _("Demande régulière (CV %(cv)s), %(months)s mois sur 12")
    else:
        why = _("Demande variable (CV %(cv)s), %(months)s mois sur 12")
    return SupplyPolicy.REORDER_POINT, why % {"cv": cv, "months": months}


def propose(
    values: dict, importance: str, regularity: str, frequency: str, *, settings=None
) -> tuple[str, int, str]:
    """Politique, fréquence de comptage (jours) et raison en clair proposées pour un article."""
    policy, why = _proposed_policy(values, importance, regularity, frequency)
    days = NON_MOVING_COUNT_DAYS if frequency == "N" else COUNT_DAYS[importance]
    if values["criticality"] == "VITAL":
        days = min(days, VITAL_MAX_COUNT_DAYS)
    return str(policy), days, f"{why} → {policy_label(policy)}."


def _classification_of(item) -> ItemClassification | None:
    try:
        return item.classification
    except ItemClassification.DoesNotExist:
        return None


def effective_policy(item) -> str:
    """Politique choisie, sinon proposée, sinon « à la demande » pour un article non stocké et
    « point de commande » pour un article stocké (lots 11.2 et 11.3)."""
    if item.supply_policy:
        return item.supply_policy
    row = _classification_of(item)
    if row is not None and row.proposed_policy:
        return row.proposed_policy
    if item.stock_policy == StockPolicy.NON_STOCKED:
        return SupplyPolicy.ON_DEMAND
    return SupplyPolicy.REORDER_POINT


def effective_count_days(item) -> int:
    """Fréquence de comptage choisie, sinon proposée, sinon 180 jours."""
    if item.count_frequency_days:
        return item.count_frequency_days
    row = _classification_of(item)
    if row is not None and row.proposed_count_days:
        return row.proposed_count_days
    return DEFAULT_COUNT_DAYS


@transaction.atomic
def confirm(items, *, user) -> int:
    """La politique choisie devient la proposée, pour les seuls articles donnés ; la fréquence
    de comptage choisie reste vide (elle suit la proposition)."""
    now = timezone.now()
    rows = (
        ItemClassification.objects.filter(item__in=[item.pk for item in items])
        .exclude(proposed_policy="")
        .select_related("item")
    )
    count = 0
    for row in rows:
        item = row.item
        item.supply_policy = row.proposed_policy
        item.supply_policy_confirmed_at = now
        item.supply_policy_confirmed_by = user
        item.updated_by = user
        item.save(
            update_fields=[
                "supply_policy",
                "supply_policy_confirmed_at",
                "supply_policy_confirmed_by",
                "updated_by",
                "updated_at",
            ]
        )
        count += 1
    return count


@transaction.atomic
def set_policy(item, *, user, supply_policy=UNSET, count_frequency_days=UNSET):
    """Choix de l'utilisateur : politique (vide = suivre la proposition) et fréquence de
    comptage (7 à 730 jours ; vide = suivre la proposition). Un paramètre absent ne change pas."""
    errors: dict[str, list[str]] = {}
    if supply_policy is not UNSET:
        supply_policy = supply_policy or ""
        if supply_policy and supply_policy not in SupplyPolicy.values:
            errors["supply_policy"] = [_("Politique d'approvisionnement inconnue.")]
    if count_frequency_days is not UNSET and count_frequency_days is not None:
        if not MIN_COUNT_DAYS <= int(count_frequency_days) <= MAX_COUNT_DAYS:
            errors["count_frequency_days"] = [
                _("Fréquence de 7 à 730 jours, ou vide pour suivre la proposition.")
            ]
    if errors:
        raise ValidationError(errors)
    fields = ["updated_by", "updated_at"]
    if supply_policy is not UNSET:
        item.supply_policy = supply_policy
        item.supply_policy_confirmed_at = timezone.now() if supply_policy else None
        item.supply_policy_confirmed_by = user if supply_policy else None
        fields += ["supply_policy", "supply_policy_confirmed_at", "supply_policy_confirmed_by"]
    if count_frequency_days is not UNSET:
        item.count_frequency_days = count_frequency_days
        fields.append("count_frequency_days")
    item.updated_by = user
    item.save(update_fields=fields)
    return item
