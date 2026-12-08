"""Classification et politiques de démonstration (lot 11.1).

Pondération : criticité des machines et de la pièce en tête, puis valeur consommée, risque
fournisseur, délai, absence d'équivalent. Classification calculée sur l'historique du stock ;
les propositions sont confirmées par le magasinier, sauf une dizaine laissées « à confirmer » ;
quelques choix manuels (un juste-à-temps, une fréquence de comptage forcée) et, si le jeu n'en
propose pas, une politique de chaque sorte, pour que les quatre soient visibles.

L'historique du stock (lot 8) est clairsemé : on y ajoute la consommation courante de quelques
consommables du magasin principal de Sfax, sortie chaque mois sur le centre de coût de la
maintenance (demande régulière pour les uns, variable pour les autres), pour que la régularité
(XYZ), la fréquence (FSN) et la méthode calendaire aient des exemples."""

from datetime import datetime, time
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.models import CostCenter, Organisation, User
from apps.core.services.notifications import suppressed
from apps.inventory.models import (
    Item,
    ItemClassification,
    ItemScoring,
    StockPolicy,
    SupplyPolicy,
    Tracking,
    Warehouse,
)
from apps.inventory.services import classification, stock

DEMO_COMPARISONS = {
    "VALUE:CRITICALITY": 1 / 2,
    "VALUE:ASSET_CRITICALITY": 1 / 2,
    "VALUE:LEAD_TIME": 3,
    "VALUE:SUPPLY_RISK": 2,
    "VALUE:SUBSTITUTABILITY": 3,
    "CRITICALITY:ASSET_CRITICALITY": 1,
    "CRITICALITY:LEAD_TIME": 3,
    "CRITICALITY:SUPPLY_RISK": 3,
    "CRITICALITY:SUBSTITUTABILITY": 4,
    "ASSET_CRITICALITY:LEAD_TIME": 3,
    "ASSET_CRITICALITY:SUPPLY_RISK": 3,
    "ASSET_CRITICALITY:SUBSTITUTABILITY": 4,
    "LEAD_TIME:SUPPLY_RISK": 1 / 2,
    "LEAD_TIME:SUBSTITUTABILITY": 2,
    "SUPPLY_RISK:SUBSTITUTABILITY": 2,
}
LEFT_TO_CONFIRM = 10
FORCED_COUNT_DAYS = 60
# Consommation courante sur les 12 derniers mois complets : quantités sorties chaque mois.
REGULAR_ITEMS = 12
REGULAR_PATTERN = (10, 9, 11, 10, 12, 9, 10, 11, 10, 9, 11, 10)  # CV ≈ 0,09 : X, F
VARIABLE_ITEMS = 6
VARIABLE_PATTERN = (2, 0, 1, 3, 0, 2, 1, 0, 3, 1, 0, 2)  # CV ≈ 0,87, 8 mois sur 12 : Y, F


def _summary(org) -> str:
    scoring = ItemScoring.objects.filter(organisation=org).first()
    rows = ItemClassification.objects.filter(item__organisation=org, item__deleted_at__isnull=True)
    if scoring is None or not rows.exists():
        return "classification des articles : pas encore calculée"
    classes = {code: rows.filter(importance=code).count() for code in "ABC"}
    items = Item.objects.filter(organisation=org)
    waiting = items.filter(supply_policy="").count()
    return (
        f"classification des articles : {sum(classes.values())} articles "
        f"(A {classes['A']}, B {classes['B']}, C {classes['C']}) ; "
        f"politiques confirmées {items.count() - waiting}, à confirmer {waiting} ; "
        f"cohérence des poids {scoring.consistency_ratio}"
    )


def _moment(month, day: int, hour: int):
    return timezone.make_aware(datetime.combine(month.replace(day=day), time(hour)))


def _regular_consumption(org, user) -> int:
    """Entrée puis sorties mensuelles de consommables (sans lot) au centre de coût de la
    maintenance du premier site ; renvoie le nombre d'articles consommés."""
    warehouse = (
        Warehouse.objects.filter(site__organisation=org, is_default=True)
        .select_related("site")
        .order_by("site__code")
        .first()
    )
    if warehouse is None:
        return 0
    centers = CostCenter.objects.filter(site=warehouse.site)
    cost_center = centers.filter(code="CC-MAINT").first() or centers.order_by("code").first()
    if cost_center is None:
        return 0
    consumables = list(
        Item.objects.filter(
            organisation=org,
            is_consumable=True,
            stock_policy=StockPolicy.STOCKED,
            tracking=Tracking.NONE,
            has_expiry=False,
        ).order_by("code")[: REGULAR_ITEMS + VARIABLE_ITEMS]
    )
    months = classification.window(timezone.localdate())
    for index, item in enumerate(consumables):
        pattern = REGULAR_PATTERN if index < REGULAR_ITEMS else VARIABLE_PATTERN
        stock.receive(
            item,
            warehouse,
            sum(pattern) + 5,
            item.reference_cost or Decimal("10"),
            user=user,
            performed_at=_moment(months[0], 1, 8),
            comment="Approvisionnement des consommables (démonstration)",
        )
        for month, quantity in zip(months, pattern, strict=True):
            if quantity:
                stock.issue(
                    item,
                    warehouse,
                    quantity,
                    user=user,
                    cost_center=cost_center,
                    performed_at=_moment(month, 12, 10),
                    comment="Consommation courante (démonstration)",
                )
    return len(consumables)


def _manual_choices(org, user) -> None:
    """Un juste-à-temps sur une pièce consommée à délai court, une fréquence de comptage forcée
    sur une pièce de classe A, puis une politique de chaque sorte si le jeu n'en a pas."""
    rows = list(
        ItemClassification.objects.filter(item__organisation=org)
        .select_related("item")
        .order_by("-score", "item__code")
    )
    consumed = [row for row in rows if row.fsn != "N" and row.item.criticality != "VITAL"]
    short = [row for row in consumed if (row.values.get("lead_time_days") or 99) <= 7]
    just_in_time = (short or consumed or rows)[0]
    classification.set_policy(just_in_time.item, user=user, supply_policy=SupplyPolicy.JUST_IN_TIME)
    first_a = next((row for row in rows if row.importance == "A"), rows[0])
    classification.set_policy(first_a.item, user=user, count_frequency_days=FORCED_COUNT_DAYS)
    chosen = set(Item.objects.filter(organisation=org).values_list("supply_policy", flat=True))
    used = {just_in_time.item_id, first_a.item_id}
    fallback = {
        SupplyPolicy.CALENDAR: [row for row in consumed if row.xyz in "XY"] or consumed,
        SupplyPolicy.REORDER_POINT: [row for row in rows if row.importance == "A"],
        SupplyPolicy.ON_DEMAND: [row for row in rows if row.fsn == "N"],
    }
    for policy, candidates in fallback.items():
        if policy in chosen:
            continue
        row = next((row for row in candidates + rows if row.item_id not in used), None)
        if row is not None:
            classification.set_policy(row.item, user=user, supply_policy=policy)
            used.add(row.item_id)


@transaction.atomic
def seed_classification(org: Organisation) -> str:
    """Idempotent : ne fait rien si l'organisation a déjà une pondération des articles."""
    if ItemScoring.objects.filter(organisation=org).exists():
        return _summary(org)
    storekeeper = User.objects.filter(organisation=org, email="magasinier@demo.gmao").first()
    with suppressed():
        classification.save_scoring(org, DEMO_COMPARISONS, user=storekeeper)
        _regular_consumption(org, storekeeper)
        classification.classify(org)
        rows = list(
            ItemClassification.objects.filter(item__organisation=org)
            .select_related("item")
            .order_by("item__code")
        )
        # Une dizaine d'articles de classe C restent « à confirmer » (les derniers par code).
        waiting = {
            row.item_id for row in [row for row in rows if row.importance == "C"][-LEFT_TO_CONFIRM:]
        }
        classification.confirm(
            [row.item for row in rows if row.item_id not in waiting], user=storekeeper
        )
        _manual_choices(org, storekeeper)
    return _summary(org)
