"""Seuils par magasin (lot 11.3, tâche 2) : proposition selon la politique de l'article, le
magasinier applique ou force ; le recalcul mensuel ne touche jamais les valeurs appliquées."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.models import Company
from apps.inventory.models import ReplenishmentPolicy
from apps.inventory.services import classification, replenishment, stock
from apps.inventory.tasks import recompute_replenishment
from apps.purchasing.models import SupplierItem

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def line(bearing, store):
    stock.receive(
        bearing,
        store,
        D(100),
        D(5),
        user=None,
        performed_at=timezone.now() - timedelta(days=500),
    )
    return stock.line_for(bearing, store)


def _supplier(org, code="SOTU", days=(10, 5, 0)):
    company = Company.objects.create(
        organisation=org,
        code=code,
        name=code,
        types=["DISTRIBUTOR"],
        manufacturing_days=days[0],
        transport_days=days[1],
        customs_days=days[2],
    )
    company.refresh_from_db()
    return company


def test_recompute_uses_twelve_months_of_issues_net_of_returns(line, bearing, store, cost_center):
    now = timezone.now()
    stock.issue(
        bearing,
        store,
        D(5),
        user=None,
        cost_center=cost_center,
        performed_at=now - timedelta(days=400),
    )
    stock.issue(
        bearing,
        store,
        D(10),
        user=None,
        cost_center=cost_center,
        performed_at=now - timedelta(days=30),
    )
    stock.return_to_stock(
        bearing,
        store,
        D(4),
        D(5),
        user=None,
        cost_center=cost_center,
        performed_at=now - timedelta(days=20),
    )
    policy = replenishment.recompute(line, apply_first=False)
    assert policy.computed["daily_mean"] == round(6 / 365, 4)
    assert policy.computed_at is not None
    # Sans `apply_first`, une proposition n'est pas appliquée.
    assert policy.reorder_point is None and policy.applied_at is None


def test_first_computation_applies_the_proposal(line, admin):
    """Retour du 2026-11-16 (point 4) : une ligne jamais réglée reçoit sa première proposition ;
    les calculs suivants ne touchent plus aux valeurs appliquées."""
    policy = replenishment.recompute(line)
    assert policy.applied_at is not None and policy.applied_by is None
    assert policy.safety_stock == D(policy.computed["safety_stock"])
    assert policy.reorder_point == D(policy.computed["reorder_point"])
    ReplenishmentPolicy.objects.filter(pk=policy.pk).update(reorder_point=D(99))
    policy = replenishment.recompute(line)
    assert policy.reorder_point == D(99)


def test_unknown_lead_time_depends_on_criticality(line, bearing):
    """Retour du 2026-11-16 (point 3) : délai inconnu → délai par défaut selon la criticité."""
    assert replenishment.recompute(line).computed["lead_days"] == 14
    for criticality, days in (("IMPORTANT", 21), ("VITAL", 30)):
        bearing.criticality = criticality
        bearing.save(update_fields=["criticality"])
        computed = replenishment.recompute(line).computed
        assert (computed["lead_days"], computed["lead_source"]) == (days, "DEFAULT")


def test_organisation_settings_override_the_defaults(org, line, bearing):
    org.settings = {
        "replenishment": {
            "default_lead_days": {"STANDARD": 10},
            "service_levels": {"STANDARD": 0.8},
        }
    }
    org.save()
    computed = replenishment.recompute(line).computed
    assert (computed["lead_days"], computed["service_level"]) == (10, 0.8)


def test_lead_time_comes_from_the_main_supplier(org, line, bearing):
    assert replenishment.recompute(line).computed["lead_days"] == 14
    supplier = _supplier(org)
    condition = SupplierItem.objects.create(
        item=bearing, supplier=supplier, unit_price=D(5), preference_rank=1
    )
    assert replenishment.recompute(line).computed["lead_days"] == 15  # délai total du tiers
    condition.lead_time_days = 21
    condition.save()
    computed = replenishment.recompute(line).computed
    assert computed["lead_days"] == 21
    assert computed["lead_source"] == "SUPPLIER_ITEM"


def test_service_level_by_criticality(line, bearing):
    assert replenishment.recompute(line).computed["service_level"] == 0.90
    bearing.criticality = "VITAL"
    bearing.save()
    line.refresh_from_db()
    assert replenishment.recompute(line).computed["service_level"] == 0.99


def test_proposal_follows_the_item_policy(line, bearing, admin):
    assert replenishment.recompute(line).computed["policy"] == "REORDER_POINT"
    classification.set_policy(bearing, user=admin, supply_policy="CALENDAR")
    line.refresh_from_db()
    computed = replenishment.recompute(line).computed
    assert computed["policy"] == "CALENDAR" and computed["period_days"] == 30
    classification.set_policy(bearing, user=admin, supply_policy="JUST_IN_TIME")
    line.refresh_from_db()
    computed = replenishment.recompute(line).computed
    assert computed["policy"] == "JUST_IN_TIME" and computed["reorder_point"] is None


def test_recompute_never_overwrites_applied_or_forced_values(line, admin):
    policy = replenishment.recompute(line)
    replenishment.apply(policy, user=admin)
    policy.refresh_from_db()
    applied = (policy.safety_stock, policy.reorder_point, policy.max_qty)
    policy.computed = {**policy.computed, "reorder_point": 999}
    policy.save()
    replenishment.recompute(line)
    policy.refresh_from_db()
    assert (policy.safety_stock, policy.reorder_point, policy.max_qty) == applied
    replenishment.force(policy, user=admin, safety_stock=D(2), reorder_point=D(6), max_qty=D(20))
    replenishment.recompute(line)
    policy.refresh_from_db()
    assert (policy.safety_stock, policy.reorder_point, policy.max_qty) == (D(2), D(6), D(20))
    assert policy.is_manual


def test_changing_the_item_policy_keeps_forced_values(line, bearing, admin):
    policy = replenishment.recompute(line)
    replenishment.force(policy, user=admin, safety_stock=D(3), reorder_point=D(8), max_qty=D(30))
    classification.set_policy(bearing, user=admin, supply_policy="CALENDAR")
    line.refresh_from_db()
    replenishment.recompute(line)
    policy.refresh_from_db()
    assert (policy.safety_stock, policy.reorder_point, policy.max_qty) == (D(3), D(8), D(30))
    assert policy.computed["policy"] == "CALENDAR"


def test_apply_and_force(line, admin):
    policy = replenishment.recompute(line)
    replenishment.apply(policy, user=admin)
    policy.refresh_from_db()
    assert policy.safety_stock == D(policy.computed["safety_stock"])
    assert policy.reorder_point == D(policy.computed["reorder_point"])
    assert policy.applied_by == admin and not policy.is_manual
    with pytest.raises(ValidationError) as error:
        replenishment.force(policy, user=admin, safety_stock=D(5), reorder_point=D(3))
    assert "reorder_point" in error.value.message_dict
    with pytest.raises(ValidationError):
        replenishment.force(policy, user=admin, safety_stock=D(-1))
    with pytest.raises(ValidationError):
        replenishment.force(policy, user=admin, reorder_point=D(10), max_qty=D(5))
    replenishment.force(policy, user=admin, order_qty_rule="FIXED", fixed_order_qty=D(12))
    policy.refresh_from_db()
    assert policy.order_qty_rule == "FIXED" and policy.is_manual


def test_monthly_task(line, annex, bearing):
    stock.receive(bearing, annex, D(3), D(5), user=None)
    assert recompute_replenishment() == 2
    assert ReplenishmentPolicy.objects.filter(computed_at__isnull=False).count() == 2
