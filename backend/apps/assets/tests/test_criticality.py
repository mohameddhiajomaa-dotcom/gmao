from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import criticality

pytestmark = pytest.mark.django_db
GRID = "/api/v1/criticality-grid/"
CRITERIA = ["safety", "production", "quality", "environment", "cost"]


def notes(value: int) -> dict:
    return dict.fromkeys(CRITERIA, value)


def test_the_default_grid_is_created_on_first_read(org):
    grid = criticality.get_grid(org)
    assert grid.weights == {"safety": 3, "production": 3, "quality": 2, "environment": 1, "cost": 1}
    assert (grid.threshold_a, grid.threshold_b) == (Decimal("3.00"), Decimal("2.00"))


def test_an_assessment_computes_the_weighted_score_and_the_class(machine, admin):
    scores = {"safety": 4, "production": 4, "quality": 2, "environment": 1, "cost": 2}
    assessment = criticality.assess(machine, scores, user=admin)
    machine.refresh_from_db()
    assert (assessment.weighted_score, assessment.result) == (Decimal("3.10"), "A")
    assert (machine.criticality, machine.criticality_score, machine.version) == (
        "A",
        Decimal("3.10"),
        2,
    )


@pytest.mark.parametrize(("note", "expected"), [(2, "B"), (1, "C")])
def test_thresholds_give_b_and_c(org, note, expected):
    grid = criticality.get_grid(org)
    assert criticality.compute(grid, notes(note))[1] == expected


@pytest.mark.parametrize(
    "scores",
    [{"safety": 4}, {"safety": 5, "production": 1, "quality": 1, "environment": 1, "cost": 1}],
)
def test_every_criterion_is_scored_from_1_to_4(machine, admin, scores):
    with pytest.raises(ValidationError) as error:
        criticality.assess(machine, scores, user=admin)
    assert error.value.message_dict["scores"] == ["Notez chaque critère de 1 à 4."]


def test_the_grid_returns_labelled_criteria(api_client, admin):
    api_client.force_authenticate(admin)
    body = api_client.get(GRID).json()
    assert body["criteria"][0] == {"code": "safety", "label": "Sécurité", "weight": 3}
    assert [c["code"] for c in body["criteria"]] == CRITERIA


def test_the_grid_rejects_inconsistent_thresholds(api_client, admin):
    api_client.force_authenticate(admin)
    payload = {
        "weights": {"safety": 3, "production": 3, "quality": 2, "environment": 1, "cost": 1},
        "threshold_a": "2.00",
        "threshold_b": "2.50",
    }
    body = api_client.put(GRID, payload, format="json").json()
    assert body["errors"]["threshold_a"] == ["Le seuil A doit dépasser le seuil B, entre 1 et 4."]


def test_the_grid_rejects_null_weights(api_client, admin):
    api_client.force_authenticate(admin)
    payload = {"weights": notes(0), "threshold_a": "3.00", "threshold_b": "2.00"}
    body = api_client.put(GRID, payload, format="json").json()
    assert body["errors"]["weights"] == [
        "Donnez un poids de 0 à 10 à chaque critère, au moins un poids non nul."
    ]


def test_an_admin_changes_the_grid(api_client, admin, org):
    api_client.force_authenticate(admin)
    payload = {"weights": notes(1), "threshold_a": "3.50", "threshold_b": "2.50"}
    assert api_client.put(GRID, payload, format="json").status_code == 200
    grid = criticality.get_grid(org)
    assert (grid.weights["safety"], grid.threshold_a) == (1, Decimal("3.50"))


def test_only_an_all_sites_manager_changes_the_grid(api_client, make_member, site):
    api_client.force_authenticate(make_member("maintenance_manager", site=site))
    assert api_client.get(GRID).status_code == 200
    payload = {"weights": notes(1), "threshold_a": "3.00", "threshold_b": "2.00"}
    assert api_client.put(GRID, payload, format="json").status_code == 403


def test_assessments_are_listed_newest_first(api_client, admin, machine):
    api_client.force_authenticate(admin)
    url = f"/api/v1/assets/{machine.id}/criticality-assessments/"
    for note in (1, 4):
        response = api_client.post(url, {"scores": notes(note), "comment": "Revue"}, format="json")
        assert response.status_code == 201
    rows = api_client.get(url).json()["results"]
    assert [r["result"] for r in rows] == ["A", "C"]
    assert rows[0]["assessed_by"]["id"] == str(admin.id)


def test_a_technician_cannot_assess(api_client, make_member, machine):
    api_client.force_authenticate(make_member("technician"))
    url = f"/api/v1/assets/{machine.id}/criticality-assessments/"
    assert api_client.get(url).status_code == 200
    assert api_client.post(url, {"scores": notes(2)}, format="json").status_code == 403
