"""Nouvelle DA sans prix estimé (bloc 5.2, E65) : une ligne libre non chiffrée se soumet et la DA
passe par tous les niveaux d'approbation ; une DA chiffrée garde ses niveaux."""

from decimal import Decimal

import pytest

from apps.purchasing.services import approvals
from apps.purchasing.services import requests as services

pytestmark = pytest.mark.django_db


@pytest.fixture
def leader(make_member, site):
    return make_member("team_leader", site)


def test_free_text_line_without_price_submits_through_every_level(leader, site, bearing):
    pr = services.create_request(
        user=leader,
        site=site,
        lines=[
            {"item": bearing, "quantity": Decimal(1), "estimated_unit_price": Decimal(10)},
            {"description": "Joint spécial sur plan", "quantity": Decimal(2)},
        ],
    )
    services.submit(pr, user=leader)
    assert pr.status == "SUBMITTED"
    assert pr.estimated_total == Decimal("10.000")
    levels = [rule.level for rule in approvals.required_levels(pr)]
    assert levels == [rule.level for rule in approvals.rules_for(pr.organisation_id)]
    assert len(levels) > 1


def test_priced_request_keeps_its_levels(leader, site, bearing):
    pr = services.create_request(
        user=leader,
        site=site,
        lines=[{"item": bearing, "quantity": Decimal(1), "estimated_unit_price": Decimal(10)}],
    )
    services.submit(pr, user=leader)
    assert [rule.level for rule in approvals.required_levels(pr)] == [1]


def test_api_exposes_unpriced_lines(api_client, leader, site):
    api_client.force_authenticate(leader)
    response = api_client.post(
        "/api/v1/purchase-requests/",
        {"site": str(site.pk), "lines": [{"description": "Joint spécial", "quantity": "2"}]},
        format="json",
    )
    assert response.status_code == 201, response.content
    assert response.json()["unpriced_lines"] == 1
    submitted = api_client.post(f"/api/v1/purchase-requests/{response.json()['id']}/submit/")
    assert submitted.status_code == 200, submitted.content
