"""Pondération des critères par AHP (lot 10.2, tâche 2)."""

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.purchasing.models import SupplierScoring
from apps.purchasing.services import ahp

pytestmark = pytest.mark.django_db

CONSISTENT = {
    "PRICE:LEAD_TIME": 2,
    "PRICE:ON_TIME": 4,
    "PRICE:CONFORMITY": 4,
    "LEAD_TIME:ON_TIME": 2,
    "LEAD_TIME:CONFORMITY": 2,
    "ON_TIME:CONFORMITY": 1,
}
INCONSISTENT = {"PRICE:LEAD_TIME": 9, "LEAD_TIME:ON_TIME": 9, "PRICE:ON_TIME": 1 / 9}


def test_consistent_matrix_gives_back_its_weights():
    result = ahp.evaluate(CONSISTENT)
    weights = result["weights"]
    assert weights["PRICE"] == pytest.approx(0.5, abs=1e-6)
    assert weights["LEAD_TIME"] == pytest.approx(0.25, abs=1e-6)
    assert weights["ON_TIME"] == pytest.approx(0.125, abs=1e-6)
    assert weights["CONFORMITY"] == pytest.approx(0.125, abs=1e-6)
    assert result["consistency_ratio"] == pytest.approx(0, abs=1e-6)
    assert result["consistent"] is True


def test_equal_comparisons_give_equal_weights():
    result = ahp.evaluate({})
    assert all(value == pytest.approx(0.25) for value in result["weights"].values())


def test_reciprocal_values():
    weights = ahp.evaluate({"PRICE:LEAD_TIME": 1 / 3})["weights"]
    assert weights["LEAD_TIME"] > weights["PRICE"]
    matrix = ahp.matrix({"PRICE:LEAD_TIME": 1 / 3})
    assert matrix[1][0] == pytest.approx(3)


def test_inconsistent_matrix_is_refused(org, buyer):
    result = ahp.evaluate(INCONSISTENT)
    assert result["consistency_ratio"] > 0.10 and result["consistent"] is False
    before = ahp.current(org).weights
    with pytest.raises(BusinessRuleError) as error:
        ahp.save(org, INCONSISTENT, user=buyer)
    assert error.value.code == "inconsistent"
    assert SupplierScoring.objects.get(organisation=org).weights == before


@pytest.mark.parametrize("value", [10, 2.5, 0, -3])
def test_value_outside_saaty_scale_is_refused(value):
    with pytest.raises(ValidationError):
        ahp.matrix({"PRICE:LEAD_TIME": value})


def test_unknown_pair_is_refused():
    with pytest.raises(ValidationError):
        ahp.matrix({"PRICE:COLOUR": 3})


def test_default_scoring_is_created_with_equal_weights(org):
    scoring = ahp.current(org)
    assert scoring.weights == {
        "PRICE": 0.25,
        "LEAD_TIME": 0.25,
        "ON_TIME": 0.25,
        "CONFORMITY": 0.25,
    }
    assert float(scoring.consistency_ratio) == 0


URL = "/api/v1/supplier-scoring/"


def test_buyer_saves_weights(api_client, buyer):
    api_client.force_authenticate(buyer)
    response = api_client.put(URL, {"comparisons": CONSISTENT}, format="json")
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["weights"]["PRICE"] == pytest.approx(0.5)
    assert body["can_edit"] is True
    assert body["updated_by_name"] == buyer.full_name
    assert api_client.get(URL).json()["comparisons"]["PRICE:ON_TIME"] == 4


def test_inconsistent_weights_are_refused_by_the_api(api_client, buyer):
    api_client.force_authenticate(buyer)
    response = api_client.put(URL, {"comparisons": INCONSISTENT}, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "inconsistent"


def test_maintenance_manager_reads_but_cannot_change_weights(api_client, manager):
    api_client.force_authenticate(manager)
    body = api_client.get(URL).json()
    assert body["can_edit"] is False and len(body["pairs"]) == 6
    response = api_client.put(URL, {"comparisons": CONSISTENT}, format="json")
    assert response.status_code == 403


def test_preview_does_not_save(api_client, buyer, org):
    api_client.force_authenticate(buyer)
    response = api_client.post(URL + "preview/", {"comparisons": INCONSISTENT}, format="json")
    assert response.status_code == 200
    assert response.json()["consistent"] is False
    assert ahp.current(org).weights["PRICE"] == 0.25
