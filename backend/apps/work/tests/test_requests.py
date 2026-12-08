import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.assets.services.status import change_status
from apps.common.exceptions import BusinessRuleError
from apps.core.models import Notification
from apps.work.models import RequestStatus, WorkRequest
from apps.work.services import requests

pytestmark = pytest.mark.django_db


def make(user, *, asset=None, location=None, title="Fuite d'huile", **fields):
    return requests.create_request(user=user, asset=asset, location=location, title=title, **fields)


def test_a_request_on_a_machine_takes_its_site_and_a_code(requester, machine):
    wr = make(requester, asset=machine, urgency="URGENT", production_stopped=True)
    assert wr.site == machine.site
    assert wr.code == f"DI-{timezone.localdate().year}-00001"
    assert (wr.status, wr.urgency, wr.source) == ("SUBMITTED", "URGENT", "WEB")
    assert wr.requested_by == requester and wr.requested_at is not None


def test_a_request_on_a_location(requester, line):
    wr = make(requester, location=line, title="Éclairage en panne")
    assert wr.site == line.site and wr.asset is None


def test_a_request_needs_a_target(requester):
    with pytest.raises(ValidationError) as error:
        make(requester)
    assert "asset" in error.value.message_dict


def test_a_request_on_another_site_is_refused(requester, other_machine):
    with pytest.raises(ValidationError) as error:
        make(requester, asset=other_machine)
    assert "asset" in error.value.message_dict


def test_a_decommissioned_machine_is_refused(requester, machine):
    change_status(machine, "DECOMMISSIONED", "Vendue")
    machine.refresh_from_db()
    with pytest.raises(ValidationError) as error:
        make(requester, asset=machine)
    assert error.value.message_dict["asset"] == ["Machine réformée."]


def test_a_rejection_needs_a_reason_and_notifies_the_requester(requester, manager_user, machine):
    wr = make(requester, asset=machine)
    with pytest.raises(ValidationError) as error:
        requests.reject_request(wr, user=manager_user, reason=" ")
    assert "reason" in error.value.message_dict
    requests.reject_request(wr, user=manager_user, reason="Doublon de la demande précédente")
    wr.refresh_from_db()
    assert wr.status == RequestStatus.REJECTED
    assert wr.rejection_reason == "Doublon de la demande précédente"
    assert wr.triaged_by == manager_user and wr.triaged_at is not None
    assert Notification.objects.filter(recipient=requester, event_type="WR_STATUS").count() == 1


def test_a_request_is_triaged_only_once(requester, manager_user, machine):
    wr = make(requester, asset=machine)
    requests.reject_request(wr, user=manager_user, reason="Hors périmètre")
    with pytest.raises(BusinessRuleError) as error:
        requests.reject_request(wr, user=manager_user, reason="Encore")
    assert error.value.code == "already_triaged"


def test_merge_targets_must_be_open_and_on_the_same_site(
    requester, manager_user, machine, other_machine, make_member, other_site
):
    first = make(requester, asset=machine)
    rejected = make(requester, asset=machine)
    requests.reject_request(rejected, user=manager_user, reason="Erreur")
    elsewhere = make(make_member("requester", other_site), asset=other_machine)
    for into in (first, rejected, elsewhere):
        with pytest.raises(ValidationError) as error:
            requests.merge_request(first, into=into, user=manager_user)
        assert "into" in error.value.message_dict
    duplicate = make(requester, asset=machine)
    requests.merge_request(duplicate, into=first, user=manager_user)
    duplicate.refresh_from_db()
    assert (duplicate.status, duplicate.merged_into) == (RequestStatus.MERGED, first)


def test_the_requester_cancels_until_triage(requester, manager_user, machine):
    wr = make(requester, asset=machine)
    requests.cancel_request(wr, user=requester)
    wr.refresh_from_db()
    assert wr.status == RequestStatus.CANCELLED
    other = make(requester, asset=machine)
    requests.reject_request(other, user=manager_user, reason="Hors périmètre")
    with pytest.raises(BusinessRuleError) as error:
        requests.cancel_request(other, user=requester)
    assert error.value.code == "not_open"


@pytest.mark.parametrize(
    ("urgency", "stopped", "priority"),
    [("URGENT", True, 1), ("URGENT", False, 2), ("NORMAL", True, 3), ("LOW", False, 4)],
)
def test_priority_follows_the_urgency(urgency, stopped, priority):
    assert requests.priority_for(urgency, stopped) == priority


def test_similar_requests_are_open_ones_on_the_same_machine(
    requester, manager_user, machine, component
):
    wr = make(requester, asset=machine)
    on_component = make(requester, asset=component, title="Moteur bruyant")
    rejected = make(requester, asset=machine)
    requests.reject_request(rejected, user=manager_user, reason="Erreur")
    assert list(requests.similar_requests(wr)) == [on_component]
    assert set(WorkRequest.objects.values_list("site_id", flat=True)) == {machine.site_id}
