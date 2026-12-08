from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Notification
from apps.purchasing.services import approvals
from apps.purchasing.services import requests as services

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def manager(make_member, site):
    return make_member("maintenance_manager", site)


@pytest.fixture
def leader(make_member, site):
    return make_member("team_leader", site)


def request(user, site, item, total, *, quantity="1"):
    quantity = D(quantity)
    return services.create_request(
        user=user,
        site=site,
        lines=[
            {
                "item": item,
                "quantity": quantity,
                "estimated_unit_price": (D(total) / quantity).quantize(D("0.001")),
            }
        ],
    )


def test_a_small_request_needs_level_one(leader, manager, site, bearing):
    pr = request(leader, site, bearing, "3000", quantity="10")
    assert pr.code.startswith("DA-")
    services.submit(pr, user=leader)
    assert (pr.status, pr.current_level, pr.estimated_total) == ("SUBMITTED", 1, D("3000.000"))
    services.approve(pr, user=manager)
    assert pr.status == "APPROVED"
    assert pr.approvals.count() == 1


def test_a_large_request_goes_through_both_levels(leader, manager, admin, site, bearing):
    pr = request(leader, site, bearing, "8000")
    services.submit(pr, user=leader)
    with pytest.raises(PermissionDenied):
        services.approve(pr, user=admin)  # l'administrateur ne saute pas le niveau 1
    services.approve(pr, user=manager)
    assert (pr.status, pr.current_level) == ("SUBMITTED", 2)
    with pytest.raises(PermissionDenied):
        services.approve(pr, user=manager)
    services.approve(pr, user=admin)
    assert pr.status == "APPROVED"


def test_threshold_boundaries(leader, site, bearing):
    exact = request(leader, site, bearing, "5000.000")
    above = request(leader, site, bearing, "5000.001")
    assert [rule.level for rule in approvals.required_levels(exact)] == [1]
    assert [rule.level for rule in approvals.required_levels(above)] == [1, 2]


def test_the_requester_does_not_approve_his_own_request(manager, site, bearing):
    pr = request(manager, site, bearing, "300")
    services.submit(pr, user=manager)
    assert not approvals.can_approve(manager, pr)
    with pytest.raises(PermissionDenied):
        services.approve(pr, user=manager)


def test_a_manager_of_another_site_does_not_approve(leader, make_member, other_site, site, bearing):
    pr = request(leader, site, bearing, "300")
    services.submit(pr, user=leader)
    with pytest.raises(PermissionDenied):
        services.approve(pr, user=make_member("maintenance_manager", other_site))


def test_rejection_needs_a_comment_and_is_final(leader, manager, site, bearing):
    pr = request(leader, site, bearing, "300")
    services.submit(pr, user=leader)
    with pytest.raises(ValidationError) as error:
        services.reject(pr, user=manager, comment=" ")
    assert "comment" in error.value.message_dict
    services.reject(pr, user=manager, comment="Pièce disponible à Sousse")
    assert pr.status == "REJECTED"
    with pytest.raises(BusinessRuleError):
        services.approve(pr, user=manager)


def test_a_submitted_request_is_read_only_until_back_to_draft(leader, site, bearing):
    pr = request(leader, site, bearing, "300")
    services.submit(pr, user=leader)
    with pytest.raises(BusinessRuleError):
        services.update_request(pr, user=leader, justification="Autre")
    services.back_to_draft(pr, user=leader)
    services.update_request(pr, user=leader, justification="Autre")
    assert (pr.status, pr.justification) == ("DRAFT", "Autre")


def test_submission_without_price_goes_through_every_level(leader, site, bearing):
    # Bloc 5.2 (E65) : le prix estimé n'est plus exigé ; tous les niveaux d'approbation.
    pr = services.create_request(
        user=leader, site=site, lines=[{"description": "Joint spécial", "quantity": D(2)}]
    )
    services.submit(pr, user=leader)
    assert pr.status == "SUBMITTED"
    assert len(approvals.required_levels(pr)) == len(approvals.rules_for(pr.organisation_id))


def test_the_approvers_are_notified(leader, manager, site, bearing):
    pr = request(leader, site, bearing, "300")
    services.submit(pr, user=leader)
    assert Notification.objects.filter(recipient=manager, event_type="APPROVAL_REQUIRED").exists()


def test_to_approve_lists_mine_only(api_client, leader, manager, site, bearing):
    mine = request(leader, site, bearing, "300")
    services.submit(mine, user=leader)
    request(leader, site, bearing, "400")  # brouillon
    api_client.force_authenticate(manager)
    rows = api_client.get("/api/v1/purchase-requests/", {"to_approve": "true"}).json()["results"]
    assert [row["code"] for row in rows] == [mine.code]
    assert rows[0]["can_approve"] is True


def test_who_creates_requests(api_client, make_member, site, bearing, leader):
    body = {
        "site": str(site.pk),
        "lines": [{"item": str(bearing.pk), "quantity": "2", "estimated_unit_price": "20"}],
    }
    api_client.force_authenticate(make_member("technician", site))
    assert api_client.post("/api/v1/purchase-requests/", body, format="json").status_code == 403
    api_client.force_authenticate(leader)
    response = api_client.post("/api/v1/purchase-requests/", body, format="json")
    assert response.status_code == 201, response.data
    created = response.json()
    assert created["estimated_total"] == "40.000"
    submitted = api_client.post(f"/api/v1/purchase-requests/{created['id']}/submit/")
    assert submitted.status_code == 200, submitted.data
    assert submitted.json()["status"] == "SUBMITTED"


def test_editing_a_draft_with_its_site(api_client, leader, site, other_site, bearing):
    row = request(leader, site, bearing, "100")
    api_client.force_authenticate(leader)
    url = f"/api/v1/purchase-requests/{row.pk}/"
    lines = [{"item": str(bearing.pk), "quantity": "3", "estimated_unit_price": "50"}]
    response = api_client.patch(
        url, {"site": str(site.pk), "justification": "Arrêt PR-400", "lines": lines}, format="json"
    )
    assert response.status_code == 200, response.json()
    assert response.json()["estimated_total"] == "150.000"
    # Le site d'une DA ne change pas (champ en lecture seule à la modification).
    moved = api_client.patch(url, {"site": str(other_site.pk)}, format="json")
    assert moved.status_code == 200
    assert moved.json()["site"] == str(site.pk)
