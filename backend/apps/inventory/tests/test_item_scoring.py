"""Pondération des critères de classification des articles (lot 11.1, tâche 1)."""

import pytest

from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import ItemScoring
from apps.inventory.services import classification

pytestmark = pytest.mark.django_db
URL = "/api/v1/item-scoring/"


def test_default_item_weights_are_equal(org):
    scoring = classification.current_scoring(org)
    assert set(scoring.weights) == set(classification.CRITERIA)
    assert all(value == pytest.approx(1 / 6, abs=1e-4) for value in scoring.weights.values())


def test_inconsistent_item_weights_are_refused(org, make_member):
    before = classification.current_scoring(org).weights
    bad = {
        "VALUE:CRITICALITY": 9,
        "CRITICALITY:ASSET_CRITICALITY": 9,
        "VALUE:ASSET_CRITICALITY": 1 / 9,
    }
    with pytest.raises(BusinessRuleError) as error:
        classification.save_scoring(org, bad, user=make_member("storekeeper"))
    assert error.value.code == "inconsistent"
    assert ItemScoring.objects.get(organisation=org).weights == before


def test_storekeeper_saves_item_weights(api_client, make_member):
    api_client.force_authenticate(make_member("storekeeper"))
    response = api_client.put(URL, {"comparisons": {"CRITICALITY:VALUE": 3}}, format="json")
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["weights"]["CRITICALITY"] > body["weights"]["VALUE"]
    assert len(body["pairs"]) == 15 and body["can_edit"] is True


def test_buyer_reads_item_weights_only(api_client, make_member):
    api_client.force_authenticate(make_member("buyer"))
    assert api_client.get(URL).status_code == 200
    response = api_client.put(URL, {"comparisons": {}}, format="json")
    assert response.status_code == 403


def test_preview_does_not_save(api_client, make_member, org):
    api_client.force_authenticate(make_member("storekeeper"))
    response = api_client.post(
        URL + "preview/", {"comparisons": {"VALUE:CRITICALITY": 5}}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["weights"]["VALUE"] > 0.2
    assert classification.current_scoring(org).weights["VALUE"] == pytest.approx(1 / 6, abs=1e-4)
