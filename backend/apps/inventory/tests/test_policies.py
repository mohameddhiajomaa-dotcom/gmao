"""Politique d'approvisionnement et fréquence de comptage par article (lot 11.1, tâche 3)."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.inventory.models import ItemClassification, SupplyPolicy
from apps.inventory.services import classification, items

pytestmark = pytest.mark.django_db
D = Decimal


def _values(**overrides):
    row = {
        "code": "X",
        "consumed_value": D("0"),
        "criticality": "STANDARD",
        "is_strategic": False,
        "stocked": True,
        "asset_criticality": None,
        "lead_time_days": None,
        "suppliers": 1,
        "substitution": "NONE",
        "monthly": [D("0")] * 12,
        "planned_share": D("0"),
    }
    row.update(overrides)
    return row


SOME = [D("4"), D("0"), D("9"), D("0")] * 3  # 6 mois sur 12, très irrégulier
REGULAR = [D("5"), D("15")] * 6  # CV 0,5, 12 mois sur 12


def _policy(values, importance, regularity, frequency):
    return classification.propose(values, importance, regularity, frequency)[0]


# Propositions, une par règle (dans l'ordre)


def test_non_moving_vital_item_keeps_a_reorder_point():
    assert _policy(_values(criticality="VITAL"), "C", "Z", "N") == "REORDER_POINT"
    assert _policy(_values(is_strategic=True), "C", "Z", "N") == "REORDER_POINT"


def test_non_moving_item_is_bought_on_demand():
    assert _policy(_values(), "C", "Z", "N") == "ON_DEMAND"


def test_non_stocked_item_is_bought_on_demand():
    values = _values(stocked=False, monthly=REGULAR, criticality="VITAL")
    assert _policy(values, "A", "X", "F") == "ON_DEMAND"


def test_planned_short_lead_item_is_just_in_time():
    planned = _values(monthly=SOME, lead_time_days=5, planned_share=D("0.75"))
    assert _policy(planned, "B", "Z", "F") == "JUST_IN_TIME"
    assert _policy({**planned, "planned_share": D("0.59")}, "B", "Y", "F") == "REORDER_POINT"
    assert _policy({**planned, "lead_time_days": 8}, "B", "Y", "F") == "REORDER_POINT"
    assert _policy({**planned, "lead_time_days": None}, "B", "Y", "F") == "REORDER_POINT"
    assert _policy({**planned, "criticality": "VITAL"}, "B", "Y", "F") == "REORDER_POINT"


def test_unfilled_lead_time_is_not_just_in_time():
    """Un délai à 0 (délais du tiers non renseignés) ne vaut pas un délai court."""
    planned = _values(monthly=SOME, lead_time_days=0, planned_share=D("0.9"))
    assert _policy(planned, "B", "Y", "F") == "REORDER_POINT"


def test_erratic_a_item_keeps_a_reorder_point():
    assert _policy(_values(monthly=SOME), "A", "Z", "F") == "REORDER_POINT"
    assert _policy(_values(monthly=SOME, criticality="VITAL"), "C", "Z", "S") == "REORDER_POINT"


def test_erratic_c_item_is_bought_on_demand():
    assert _policy(_values(monthly=SOME), "C", "Z", "S") == "ON_DEMAND"


def test_regular_frequent_item_is_calendar():
    assert _policy(_values(monthly=REGULAR), "B", "X", "F") == "CALENDAR"


def test_default_is_reorder_point():
    assert _policy(_values(monthly=SOME), "B", "Y", "F") == "REORDER_POINT"
    assert _policy(_values(monthly=REGULAR), "B", "X", "S") == "REORDER_POINT"


def test_count_days_by_class_and_vital_cap():
    def days(importance, frequency, **overrides):
        values = _values(monthly=SOME, **overrides)
        return classification.propose(values, importance, "Y", frequency)[1]

    assert (days("A", "F"), days("B", "F"), days("C", "S"), days("C", "N")) == (30, 90, 180, 365)
    assert days("C", "S", criticality="VITAL") == 90
    assert days("C", "N", criticality="VITAL") == 90
    assert days("A", "F", criticality="VITAL") == 30


def test_reason_reads_in_plain_words():
    reason = classification.propose(_values(monthly=REGULAR), "B", "X", "F")[2]
    assert (
        reason == "Demande régulière (CV 0,50) et fréquente (12 mois sur 12) → méthode calendaire."
    )
    reason = classification.propose(_values(criticality="VITAL"), "C", "Z", "N")[2]
    assert reason == "Aucune consommation en 12 mois, pièce vitale → point de commande."
    planned = _values(monthly=SOME, lead_time_days=5, planned_share=D("0.75"))
    reason = classification.propose(planned, "B", "Z", "F")[2]
    assert reason == "75 % des sorties pour des OT planifiés, délai de 5 j → juste-à-temps."


# Choix de l'utilisateur


@pytest.fixture
def make_part(org, bearings, pce):
    counter = iter(range(1, 100))

    def make(**fields):
        return items.create_item(
            organisation=org,
            category=bearings,
            stock_unit=pce,
            name=f"Pièce {next(counter)}",
            **fields,
        )

    return make


def test_classify_writes_the_proposals(make_part):
    part = make_part()
    classification.classify(part.organisation)
    row = ItemClassification.objects.get(item=part)
    assert (row.proposed_policy, row.proposed_count_days) == ("ON_DEMAND", 365)
    assert row.reason == "Aucune consommation en 12 mois → à la demande."


def test_recompute_never_overwrites_the_chosen_policy(make_part, admin):
    part = make_part()
    classification.classify(part.organisation)
    classification.set_policy(
        part, user=admin, supply_policy="JUST_IN_TIME", count_frequency_days=45
    )
    classification.classify(part.organisation)
    part.refresh_from_db()
    assert (part.supply_policy, part.count_frequency_days) == ("JUST_IN_TIME", 45)
    assert part.supply_policy_confirmed_by == admin
    assert ItemClassification.objects.get(item=part).proposed_policy == "ON_DEMAND"


def test_confirm_only_touches_the_given_items(make_part, admin):
    first, second, third = make_part(), make_part(), make_part()
    classification.classify(first.organisation)
    assert classification.confirm([first, second], user=admin) == 2
    for part in (first, second, third):
        part.refresh_from_db()
    assert first.supply_policy == second.supply_policy == "ON_DEMAND"
    assert first.supply_policy_confirmed_at is not None
    assert first.count_frequency_days is None  # la fréquence suit la proposition
    assert third.supply_policy == ""


def test_frequency_bounds(make_part, admin):
    part = make_part()
    for wrong in (6, 731):
        with pytest.raises(ValidationError) as error:
            classification.set_policy(part, user=admin, count_frequency_days=wrong)
        assert "count_frequency_days" in error.value.message_dict
    with pytest.raises(ValidationError) as error:
        classification.set_policy(part, user=admin, supply_policy="KANBAN")
    assert "supply_policy" in error.value.message_dict
    classification.set_policy(part, user=admin, count_frequency_days=7)
    classification.set_policy(part, user=admin, count_frequency_days=730)
    part.refresh_from_db()
    assert part.count_frequency_days == 730
    classification.set_policy(part, user=admin, count_frequency_days=None)
    part.refresh_from_db()
    assert part.count_frequency_days is None


def test_effective_values_fall_back(make_part, admin):
    stocked, bought = make_part(), make_part(stock_policy="NON_STOCKED")
    assert classification.effective_policy(stocked) == SupplyPolicy.REORDER_POINT
    assert classification.effective_policy(bought) == SupplyPolicy.ON_DEMAND
    assert classification.effective_count_days(stocked) == 180
    classification.classify(stocked.organisation)
    stocked = type(stocked).objects.get(pk=stocked.pk)
    assert classification.effective_policy(stocked) == "ON_DEMAND"
    assert classification.effective_count_days(stocked) == 365
    classification.set_policy(
        stocked, user=admin, supply_policy="CALENDAR", count_frequency_days=60
    )
    stocked = type(stocked).objects.get(pk=stocked.pk)
    assert classification.effective_policy(stocked) == "CALENDAR"
    assert classification.effective_count_days(stocked) == 60


# API


def test_storekeeper_sets_a_policy_and_technician_cannot(api_client, make_member, make_part):
    part = make_part()
    classification.classify(part.organisation)
    url = f"/api/v1/items/{part.pk}/supply-policy/"
    payload = {"supply_policy": "JUST_IN_TIME", "count_frequency_days": 30}
    api_client.force_authenticate(make_member("technician"))
    assert api_client.patch(url, payload, format="json").status_code == 403
    assert (
        api_client.post(
            "/api/v1/item-classifications/confirm/", {"items": [str(part.pk)]}, format="json"
        ).status_code
        == 403
    )
    api_client.force_authenticate(make_member("storekeeper"))
    response = api_client.patch(url, payload, format="json")
    assert response.status_code == 200, response.json()
    body = response.json()
    assert (body["effective_policy"], body["effective_count_days"]) == ("JUST_IN_TIME", 30)
    item = api_client.get(f"/api/v1/items/{part.pk}/").json()
    assert item["supply_policy"] == "JUST_IN_TIME" and item["effective_count_days"] == 30
    response = api_client.patch(url, {"count_frequency_days": None}, format="json")
    assert response.json()["effective_count_days"] == 365  # retour à la fréquence proposée
    assert response.json()["supply_policy"] == "JUST_IN_TIME"


def test_confirm_and_filters_over_the_api(api_client, make_member, make_part):
    first, second = make_part(), make_part()
    classification.classify(first.organisation)
    api_client.force_authenticate(make_member("storekeeper"))
    url = "/api/v1/item-classifications/"
    assert api_client.get(url, {"to_confirm": "true"}).json()["count"] == 2
    response = api_client.post(url + "confirm/", {"items": [str(first.pk)]}, format="json")
    assert response.status_code == 200 and response.json() == {"confirmed": 1}
    rows = api_client.get(url, {"to_confirm": "true"}).json()["results"]
    assert [row["item"] for row in rows] == [str(second.pk)]
    api_client.patch(
        f"/api/v1/items/{first.pk}/supply-policy/", {"supply_policy": "CALENDAR"}, format="json"
    )
    rows = api_client.get(url, {"policy_mismatch": "true"}).json()["results"]
    assert [(row["item"], row["supply_policy"]) for row in rows] == [(str(first.pk), "CALENDAR")]
    one = api_client.get(url, {"item": str(first.pk)}).json()["results"]
    assert len(one) == 1 and one[0]["proposed_policy"] == "ON_DEMAND"
