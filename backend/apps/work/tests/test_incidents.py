"""Lot 23.2 (E78) : incidents et presque-accidents — déclaration, analyse, clôture, droits."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.rbac import has_perm_somewhere
from apps.work.models import IncidentStatus
from apps.work.services import incidents

pytestmark = pytest.mark.django_db


def _declare(user, **fields):
    data = {
        "incident_type": "NEAR_MISS",
        "severity": "MEDIUM",
        "occurred_at": timezone.now() - timedelta(hours=2),
        "description": "Chute d'une clé depuis la passerelle, personne en dessous.",
    }
    data.update(fields)
    return incidents.declare(user=user, **data)


def test_declare_from_work_order_takes_site_and_asset(make_wo, technician_user, technician):
    work_order = make_wo()
    incident = _declare(technician_user, work_order=work_order, involved=[technician])
    assert incident.code.startswith("INC-")
    assert (incident.site_id, incident.asset_id) == (work_order.site_id, work_order.asset_id)
    assert incident.status == IncidentStatus.OPEN and incident.declared_by == technician_user
    assert list(incident.involved.all()) == [technician]


def test_declare_without_work_order_needs_site(make_member, site, machine, other_machine):
    hse = make_member("hse", site)
    with pytest.raises(ValidationError):
        _declare(hse)
    incident = _declare(hse, site=site, asset=machine)
    assert incident.work_order is None and incident.site == site
    with pytest.raises(ValidationError):
        _declare(hse, site=site, asset=other_machine)


def test_involved_people_must_be_of_the_site(make_wo, manager_user, make_employee, other_site):
    stranger = make_employee("M0099", "Sami", "Ferchichi", site=other_site)
    with pytest.raises(ValidationError):
        _declare(manager_user, work_order=make_wo(), involved=[stranger])


def test_close_needs_analysis(make_wo, manager_user):
    incident = _declare(manager_user, work_order=make_wo())
    with pytest.raises(BusinessRuleError):
        incidents.close(incident, user=manager_user)
    with pytest.raises(ValidationError):
        incidents.analyse(incident, user=manager_user, causes="", corrective_actions="Rambarde")
    incidents.analyse(
        incident,
        user=manager_user,
        causes="Pas de filet sous la passerelle",
        corrective_actions="Poser des plinthes et un filet",
    )
    assert incident.status == IncidentStatus.ANALYSED
    incidents.close(incident, user=manager_user)
    assert incident.status == IncidentStatus.CLOSED and incident.closed_by == manager_user
    incidents.reopen(incident, user=manager_user)
    assert incident.status == IncidentStatus.ANALYSED


def test_rights_declare_vs_manage(make_member, site, technician_user, manager_user):
    hse = make_member("hse", site)
    for user in (technician_user, hse, manager_user):
        assert has_perm_somewhere(user, "work.add_safetyincident"), user
    assert not has_perm_somewhere(technician_user, "work.change_safetyincident")
    assert has_perm_somewhere(hse, "work.change_safetyincident")
    assert has_perm_somewhere(manager_user, "work.change_safetyincident")
    assert not has_perm_somewhere(make_member("storekeeper", site), "work.add_safetyincident")
