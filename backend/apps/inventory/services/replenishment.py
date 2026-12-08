"""Réapprovisionnement (SPEC 10.4, D19, lot 11.3) : calculs des seuils par magasin selon la
politique de l'article — stock de sécurité, point de commande, niveau de recomplètement de la
méthode calendaire, loi de Poisson pour les faibles rotations, quantité économique de Wilson.

Les calculs sont des fonctions pures (bibliothèque standard) ; les seuils proposés sont arrondis à
l'unité supérieure. Le système propose, le magasinier applique ou force."""

import math
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from statistics import NormalDist, fmean, pstdev

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.utils.translation import gettext as _

REORDER_POINT = "REORDER_POINT"
CALENDAR = "CALENDAR"
JUST_IN_TIME = "JUST_IN_TIME"
ON_DEMAND = "ON_DEMAND"
NORMAL = "NORMAL"
POISSON = "POISSON"

DEFAULT_SETTINGS = {
    "service_levels": {"VITAL": 0.99, "IMPORTANT": 0.95, "STANDARD": 0.90},
    "ordering_cost": 50.0,  # coût de passation d'une commande (TND)
    "holding_rate": 0.20,  # coût de possession annuel, en part du CUMP
    # Délai quand celui du fournisseur principal est inconnu, selon la criticité (retour du
    # 2026-11-16) : plus long pour une pièce vitale, donc plus prudent.
    "default_lead_days": {"VITAL": 30, "IMPORTANT": 21, "STANDARD": 14},
    "poisson_max_mean": 5.0,  # demande moyenne sur l'horizon en deçà de laquelle : Poisson
    "calendar_period_days": 30,
    "jit_margin_days": 2,  # jours ouvrés
}
DAYS_PER_YEAR = 365
EPSILON = 1e-9


def ceil(value: float) -> int:
    """Arrondi à l'unité supérieure, sans tomber sur l'unité suivante par erreur d'arrondi."""
    return max(math.ceil(round(value, 6) - EPSILON), 0)


def z_for(service_level: float) -> float:
    return NormalDist().inv_cdf(service_level)


def demand_stats(daily) -> tuple[float, float]:
    """(moyenne, écart-type) de la demande journalière, tous les jours comptés (zéros compris)."""
    values = [float(value) for value in daily or []]
    if not values:
        return 0.0, 0.0
    return fmean(values), pstdev(values)


def safety_stock(z: float, sigma: float, days: float) -> float:
    return max(z * sigma * math.sqrt(max(days, 0)), 0.0)


def reorder_point(daily_mean: float, lead: float, safety: float) -> float:
    return daily_mean * lead + safety


def order_up_to(daily_mean: float, period: float, lead: float, safety: float) -> float:
    return daily_mean * (period + lead) + safety


def poisson_threshold(mean: float, service_level: float) -> int:
    """Plus petit s tel que P(D ≤ s) ≥ taux de service, D suivant une loi de Poisson."""
    if mean <= 0:
        return 0
    term = math.exp(-mean)
    total = term
    s = 0
    while total < service_level and s < 10_000:
        s += 1
        term *= mean / s
        total += term
    return s


def eoq(annual_demand: float, ordering_cost: float, holding_cost: float) -> float | None:
    """Quantité économique de Wilson Q* = √(2DS/H) ; None sans demande ni coût de possession."""
    if annual_demand <= 0 or ordering_cost <= 0 or holding_cost <= 0:
        return None
    return math.sqrt(2 * annual_demand * ordering_cost / holding_cost)


def _n(value: float, places: int = 2) -> str:
    text = f"{value:.{places}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _threshold(mean_on_horizon, sigma, horizon, service_level, settings):
    """(modèle, stock de sécurité brut, seuil brut) sur un horizon (L, ou T + L)."""
    z = z_for(service_level)
    if mean_on_horizon <= float(settings["poisson_max_mean"]):
        level = poisson_threshold(mean_on_horizon, service_level)
        return POISSON, z, max(level - mean_on_horizon, 0.0), float(level)
    safety = safety_stock(z, sigma, horizon)
    return NORMAL, z, safety, mean_on_horizon + safety


def propose(
    *,
    policy: str,
    lead_days: int,
    period_days: int,
    service_level: float,
    strategic: bool,
    unit_cost: float,
    settings: dict,
    daily=None,
    daily_mean: float | None = None,
    sigma: float | None = None,
) -> dict:
    """Seuils proposés pour une ligne de stock selon la politique de l'article.

    La demande vient de `daily` (une valeur par jour) ou directement de `daily_mean` et `sigma`."""
    if daily_mean is None:
        daily_mean, sigma = demand_stats(daily)
    sigma = sigma or 0.0
    lead = max(int(lead_days), 0)
    period = max(int(period_days), 1)
    floor = 1 if strategic else 0
    holding = float(settings["holding_rate"]) * float(unit_cost or 0)
    quantity = eoq(daily_mean * DAYS_PER_YEAR, float(settings["ordering_cost"]), holding)
    result = {
        "policy": policy,
        "daily_mean": round(daily_mean, 4),
        "sigma": round(sigma, 4),
        "lead_days": lead,
        "period_days": period if policy == CALENDAR else None,
        "service_level": service_level,
        "z": round(z_for(service_level), 4),
        "model": NORMAL,
        "safety_stock": floor,
        "reorder_point": None,
        "order_up_to": None,
        "eoq": round(quantity, 2) if quantity is not None else None,
        "max_qty": None,
    }
    demand = _("Demande moyenne %(mean)s par jour (écart-type %(sigma)s) ; délai %(lead)s j") % {
        "mean": _n(daily_mean, 3),
        "sigma": _n(sigma, 3),
        "lead": lead,
    }
    if policy in (JUST_IN_TIME, ON_DEMAND):
        result["explanation"] = (
            demand
            + " ; "
            + (
                _("commande au besoin des OT, pas de stock de sécurité")
                if not strategic
                else _("commande au besoin des OT ; article stratégique : stock de sécurité 1")
            )
            + "."
        )
        return result
    horizon = lead + period if policy == CALENDAR else lead
    model, z, raw_safety, raw_level = _threshold(
        daily_mean * horizon, sigma, horizon, service_level, settings
    )
    safety = max(ceil(raw_safety), floor)
    level = max(ceil(raw_level), safety)
    result["model"] = model
    result["safety_stock"] = safety
    service = _("taux de service %(rate)s %% (z = %(z)s)") % {
        "rate": _n(service_level * 100, 1),
        "z": _n(z, 2),
    }
    if model == POISSON:
        rule = _(
            "faible rotation (%(mean)s sur %(days)s j) : loi de Poisson, seuil %(level)s, "
            "stock de sécurité %(safety)s"
        ) % {"mean": _n(daily_mean * horizon), "days": horizon, "level": level, "safety": safety}
    else:
        rule = _(
            "stock de sécurité = %(z)s × %(sigma)s × √%(days)s = %(raw)s → %(safety)s ; "
            "seuil = %(mean)s × %(days)s + %(raw)s = %(level_raw)s → %(level)s"
        ) % {
            "z": _n(z),
            "sigma": _n(sigma, 3),
            "days": horizon,
            "raw": _n(raw_safety),
            "safety": safety,
            "mean": _n(daily_mean, 3),
            "level_raw": _n(raw_level),
            "level": level,
        }
    if policy == CALENDAR:
        result["order_up_to"] = level
        result["max_qty"] = level
        what = _("revue tous les %(period)s j, niveau de recomplètement %(level)s") % {
            "period": period,
            "level": level,
        }
    else:
        result["reorder_point"] = level
        batch = ceil(quantity) if quantity is not None else max(ceil(daily_mean * lead), 1)
        result["max_qty"] = level + batch
        what = _("point de commande %(level)s ; quantité %(batch)s (%(how)s)") % {
            "level": level,
            "batch": batch,
            "how": _("Wilson") if quantity is not None else _("demande sur le délai"),
        }
    result["explanation"] = f"{demand} ; {service} ; {rule} ; {what}."
    return result


# Seuils par magasin (tâche 2) : proposer, appliquer, forcer.

WINDOW_DAYS = 365
APPLIED_FIELDS = (
    "min_qty",
    "max_qty",
    "safety_stock",
    "reorder_point",
    "order_up_to",
    "review_period_days",
    "order_qty_rule",
    "fixed_order_qty",
)


NESTED = ("service_levels", "default_lead_days")


def settings_for(organisation) -> dict:
    """Paramètres de l'organisation (`settings["replenishment"]`), sinon ceux par défaut."""
    custom = ((organisation.settings or {}) if organisation else {}).get("replenishment") or {}
    result = {
        key: dict(value) if isinstance(value, dict) else value
        for key, value in DEFAULT_SETTINGS.items()
    }
    for key, value in custom.items():
        if key in NESTED and isinstance(value, dict):
            cast = float if key == "service_levels" else int
            result[key].update({k: cast(v) for k, v in value.items() if k in result[key]})
        elif key in DEFAULT_SETTINGS and key not in NESTED:
            result[key] = type(DEFAULT_SETTINGS[key])(value)
    return result


LIMITS = {
    "ordering_cost": (0, 100_000),
    "holding_rate": (0.01, 1),
    "poisson_max_mean": (0, 50),
    "calendar_period_days": (1, 365),
    "jit_margin_days": (0, 30),
}


def validate_settings(data: dict) -> dict:
    """Paramètres saisis : tous présents, dans leurs bornes ; renvoie le dictionnaire propre."""
    errors: dict[str, list[str]] = {}
    clean: dict = {}
    for criticality in DEFAULT_SETTINGS["service_levels"]:
        try:
            level = float((data.get("service_levels") or {})[criticality])
        except (KeyError, TypeError, ValueError):
            level = None
        if level is None or not 0.5 <= level <= 0.999:
            errors[f"service_levels.{criticality}"] = [_("Taux de service de 50 % à 99,9 %.")]
        clean.setdefault("service_levels", {})[criticality] = level
        try:
            days = int((data.get("default_lead_days") or {})[criticality])
        except (KeyError, TypeError, ValueError):
            days = None
        if days is None or not 1 <= days <= 365:
            errors[f"default_lead_days.{criticality}"] = [_("Délai de 1 à 365 jours.")]
        clean.setdefault("default_lead_days", {})[criticality] = days
    for key, (low, high) in LIMITS.items():
        try:
            value = type(DEFAULT_SETTINGS[key])(data[key])
        except (KeyError, TypeError, ValueError):
            value = None
        if value is None or not low <= value <= high:
            errors[key] = [_("Valeur de %(low)s à %(high)s.") % {"low": low, "high": high}]
        clean[key] = value
    if errors:
        raise ValidationError(errors)
    return clean


@transaction.atomic
def save_settings(organisation, data: dict) -> dict:
    clean = validate_settings(data)
    organisation.settings = {**(organisation.settings or {}), "replenishment": clean}
    organisation.save(update_fields=["settings", "updated_at"])
    return settings_for(organisation)


UNSET = object()


def lead_time(item, settings: dict, *, condition=UNSET) -> tuple[int, str]:
    """Délai du fournisseur principal : celui de la condition, sinon le délai total du tiers,
    sinon le délai par défaut de l'organisation selon la criticité de la pièce."""
    from apps.purchasing.services.conditions import main_supplier

    if condition is UNSET:
        condition = main_supplier(item)
    if condition is not None:
        if condition.lead_time_days:
            return int(condition.lead_time_days), "SUPPLIER_ITEM"
        total = condition.supplier.total_lead_time_days
        if total:
            return int(total), "SUPPLIER"
    by_criticality = settings["default_lead_days"]
    days = by_criticality.get(item.criticality, by_criticality.get("STANDARD", 14))
    return int(days), "DEFAULT"


def daily_demand(line, *, today: date) -> list[float]:
    """Consommation nette (sorties − retours) de chacun des 365 jours qui précèdent `today`."""
    from apps.inventory.models import MovementType, StockMovement

    start = today - timedelta(days=WINDOW_DAYS)
    zone = timezone.get_current_timezone()
    rows = (
        StockMovement.objects.filter(
            item_stock=line,
            movement_type__in=[MovementType.ISSUE, MovementType.RETURN],
            performed_at__gte=timezone.make_aware(datetime.combine(start, time.min)),
            performed_at__lt=timezone.make_aware(datetime.combine(today, time.min)),
        )
        .annotate(day=TruncDate("performed_at", tzinfo=zone))
        .values("day")
        .annotate(total=Sum("quantity"))
    )
    values = [0.0] * WINDOW_DAYS
    for row in rows:
        values[(row["day"] - start).days] = -float(row["total"])
    return values


def _service_level(item, settings: dict) -> float:
    return float(settings["service_levels"].get(item.criticality, 0.90))


def _policy_row(line):
    from apps.inventory.models import ReplenishmentPolicy

    row, _created = ReplenishmentPolicy.objects.get_or_create(item_stock=line)
    return row


@transaction.atomic
def recompute(item_stock, *, today: date | None = None, apply_first: bool = True):
    """Proposition selon la politique effective de l'article ; les valeurs appliquées ou
    forcées ne changent pas. `apply_first` : une ligne jamais réglée (ni appliquée ni forcée)
    reçoit sa première proposition comme valeurs appliquées (retour du 2026-11-16)."""
    from apps.inventory.models import ItemStock
    from apps.inventory.services.classification import effective_policy

    today = today or timezone.localdate()
    line = ItemStock.objects.select_related(
        "item__classification", "warehouse__site__organisation"
    ).get(pk=item_stock.pk)
    item = line.item
    settings = settings_for(line.warehouse.site.organisation)
    policy = _policy_row(line)
    lead, source = lead_time(item, settings)
    unit_cost = line.average_cost or item.reference_cost or 0
    result = propose(
        policy=effective_policy(item),
        daily=daily_demand(line, today=today),
        lead_days=lead,
        period_days=policy.review_period_days or settings["calendar_period_days"],
        service_level=_service_level(item, settings),
        strategic=item.is_strategic,
        unit_cost=float(unit_cost),
        settings=settings,
    )
    result["lead_source"] = source
    result["unit_cost"] = float(unit_cost)
    policy.computed = result
    policy.computed_at = timezone.now()
    policy.save(update_fields=["computed", "computed_at", "updated_at"])
    if apply_first and policy.applied_at is None and not policy.is_manual:
        policy = apply(policy, user=None)
    return policy


def recompute_all(organisation=None, *, today: date | None = None, apply_first: bool = True) -> int:
    """Recalcul mensuel des propositions de toutes les lignes d'articles stockés."""
    from apps.inventory.models import ItemStock, StockPolicy

    lines = ItemStock.objects.filter(
        item__deleted_at__isnull=True, item__stock_policy=StockPolicy.STOCKED
    )
    if organisation is not None:
        lines = lines.filter(warehouse__site__organisation=organisation)
    count = 0
    for line in lines.only("pk"):
        recompute(line, today=today, apply_first=apply_first)
        count += 1
    return count


def _qty(value) -> Decimal | None:
    return None if value is None else Decimal(str(value))


@transaction.atomic
def apply(policy, *, user):
    """Les valeurs proposées deviennent les valeurs appliquées (les forcées sont remplacées)."""
    if not policy.computed:
        policy = recompute(policy.item_stock)
    computed = policy.computed
    policy.safety_stock = _qty(computed.get("safety_stock"))
    policy.min_qty = policy.safety_stock
    policy.reorder_point = _qty(computed.get("reorder_point"))
    policy.order_up_to = _qty(computed.get("order_up_to"))
    policy.max_qty = _qty(computed.get("max_qty"))
    policy.eoq = _qty(computed.get("eoq"))
    policy.service_level = _qty(computed.get("service_level"))
    policy.demand_model = computed.get("model") or NORMAL
    if computed.get("period_days"):
        policy.review_period_days = computed["period_days"]
    policy.is_manual = False
    policy.applied_by = user
    policy.applied_at = timezone.now()
    policy.updated_by = user
    policy.save()
    return policy


def _check(values: dict) -> dict:
    errors: dict[str, list[str]] = {}
    for field in ("min_qty", "max_qty", "safety_stock", "reorder_point", "order_up_to"):
        value = values.get(field)
        if value is not None and value < 0:
            errors[field] = [_("Valeur positive ou nulle attendue.")]
    if errors:
        return errors
    safety = values.get("safety_stock")
    point = values.get("reorder_point")
    maximum = values.get("max_qty")
    level = values.get("order_up_to")
    if safety is not None and point is not None and point < safety:
        errors["reorder_point"] = [
            _("Le point de commande ne peut pas être sous le stock de sécurité.")
        ]
    if maximum is not None and point is not None and maximum < point:
        errors["max_qty"] = [_("Le stock max ne peut pas être sous le point de commande.")]
    if level is not None and safety is not None and level < safety:
        errors["order_up_to"] = [
            _("Le niveau de recomplètement ne peut pas être sous le stock de sécurité.")
        ]
    period = values.get("review_period_days")
    if period is not None and not 1 <= int(period) <= 365:
        errors["review_period_days"] = [_("Période de 1 à 365 jours.")]
    if values.get("order_qty_rule") == "FIXED" and not (values.get("fixed_order_qty") or 0) > 0:
        errors["fixed_order_qty"] = [_("Indiquez la quantité fixe commandée.")]
    return errors


@transaction.atomic
def force(policy, *, user, **values):
    """Le magasinier saisit ses valeurs : contrôlées (≥ 0 ; max ≥ point de commande ≥ stock de
    sécurité), puis marquées « forcées »."""
    unknown = set(values) - set(APPLIED_FIELDS)
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    merged = {field: getattr(policy, field) for field in APPLIED_FIELDS}
    merged.update(values)
    errors = _check(merged)
    if errors:
        raise ValidationError(errors)
    for field, value in values.items():
        setattr(policy, field, value)
    policy.is_manual = True
    policy.applied_by = user
    policy.applied_at = timezone.now()
    policy.updated_by = user
    policy.save()
    return policy
