import pytest

from apps.assets.services.status import change_status
from apps.work.models import BaseState, WorkOrder
from apps.work.services import orders, requests

pytestmark = pytest.mark.django_db
S = BaseState


def urgent_stop(user, asset, title="Presse arrêtée"):
    return requests.create_request(
        user=user, asset=asset, title=title, urgency="URGENT", production_stopped=True
    )


def close(work_order, user, move, improvement):
    """Clôture sans les conditions de la règle 1 (testées ailleurs) : OT requalifié."""
    WorkOrder.objects.filter(pk=work_order.pk).update(wo_type=improvement)
    return move(work_order, user, S.IN_PROGRESS, S.COMPLETED, S.CLOSED)


def test_rule_02_urgent_stop_breaks_the_machine(requester, machine, component):
    wr = urgent_stop(requester, component)
    machine.refresh_from_db()
    assert machine.status == "BROKEN_DOWN"
    assert machine.status_reason == f"{wr.code} : Presse arrêtée"


def test_rule_02_normal_or_running_does_not(requester, machine):
    requests.create_request(user=requester, asset=machine, title="Bruit", urgency="URGENT")
    requests.create_request(
        user=requester, asset=machine, title="Fuite", urgency="NORMAL", production_stopped=True
    )
    machine.refresh_from_db()
    assert machine.status == "IN_SERVICE"


def test_rule_02_closing_puts_it_back_in_service(
    requester, manager_user, machine, move, improvement
):
    wo = requests.convert_request(urgent_stop(requester, machine), user=manager_user)
    close(wo, manager_user, move, improvement)
    machine.refresh_from_db()
    assert machine.status == "IN_SERVICE"
    assert machine.status_reason == f"Clôture de {wo.code}"


def test_rule_02_waits_for_the_other_open_stop(
    requester, manager_user, machine, component, move, improvement
):
    first = requests.convert_request(urgent_stop(requester, machine), user=manager_user)
    second = requests.convert_request(
        urgent_stop(requester, component, "Moteur bloqué"), user=manager_user
    )
    close(first, manager_user, move, improvement)
    machine.refresh_from_db()
    assert machine.status == "BROKEN_DOWN"
    close(second, manager_user, move, improvement)
    machine.refresh_from_db()
    assert machine.status == "IN_SERVICE"


def test_rule_02_rejected_false_alarm_releases(requester, manager_user, machine):
    wr = urgent_stop(requester, machine)
    machine.refresh_from_db()
    assert machine.status == "BROKEN_DOWN"
    requests.reject_request(wr, user=manager_user, reason="Fausse alerte : redémarrée")
    machine.refresh_from_db()
    assert machine.status == "IN_SERVICE"


def test_rule_02_cancelled_work_order_releases(requester, manager_user, machine, move):
    wo = requests.convert_request(urgent_stop(requester, machine), user=manager_user)
    machine.refresh_from_db()
    assert machine.status == "BROKEN_DOWN"
    move(wo, manager_user, S.CANCELLED, comment="Redémarrée sans intervention")
    machine.refresh_from_db()
    assert machine.status == "IN_SERVICE"


def test_rule_02_manual_status_is_kept(requester, manager_user, machine, move, improvement):
    wo = requests.convert_request(urgent_stop(requester, machine), user=manager_user)
    machine.refresh_from_db()
    assert machine.status == "BROKEN_DOWN"
    change_status(machine, "IN_MAINTENANCE", "Révision complète", user=manager_user)
    close(wo, manager_user, move, improvement)
    machine.refresh_from_db()
    assert machine.status == "IN_MAINTENANCE"


def test_rule_02_decommissioned_untouched(requester, manager_user, machine, move, improvement):
    wo = requests.convert_request(urgent_stop(requester, machine), user=manager_user)
    machine.refresh_from_db()
    assert machine.status == "BROKEN_DOWN"
    change_status(machine, "DECOMMISSIONED", "Machine vendue", user=manager_user)
    close(wo, manager_user, move, improvement)
    machine.refresh_from_db()
    assert machine.status == "DECOMMISSIONED"


def test_rule_02_unrelated_work_order_keeps_manual_breakdown(
    manager_user, machine, move, improvement
):
    """Une panne posée à la main n'est pas levée par la clôture d'un OT qui ne déclare pas
    d'arrêt (graissage, préventif…)."""
    change_status(machine, "BROKEN_DOWN", "Moteur grillé, attente pièce", user=manager_user)
    for final in (S.CLOSED, S.CANCELLED):
        wo = orders.create_work_order(
            user=manager_user, title="Graissage", wo_type=improvement, asset=machine
        )
        states = (S.APPROVED, S.IN_PROGRESS, S.COMPLETED, S.CLOSED)
        move(wo, manager_user, *(states if final == S.CLOSED else (S.CANCELLED,)))
        machine.refresh_from_db()
        assert machine.status == "BROKEN_DOWN", final


def test_rule_02_request_edited_to_urgent_stop_breaks_the_machine(requester, machine):
    wr = requests.create_request(user=requester, asset=machine, title="Bruit", urgency="NORMAL")
    requests.update_request(wr, user=requester, urgency="URGENT", production_stopped=True)
    machine.refresh_from_db()
    assert machine.status == "BROKEN_DOWN"


def test_rule_02_request_edited_to_running_releases(requester, machine):
    wr = urgent_stop(requester, machine)
    machine.refresh_from_db()
    assert machine.status == "BROKEN_DOWN"
    requests.update_request(wr, user=requester, production_stopped=False)
    machine.refresh_from_db()
    assert machine.status == "IN_SERVICE"
