"""Lot 23.1 (E78) : droits des EPI, accueils sécurité et profils externes."""

import pytest

from apps.core.rbac import has_perm_somewhere

pytestmark = pytest.mark.django_db


def test_permissions_by_role(make_member, site):
    hr = make_member("hr")
    hse = make_member("hse", site)
    manager = make_member("maintenance_manager", site)
    technician = make_member("technician", site)
    storekeeper = make_member("storekeeper", site)
    for user in (hr, hse, manager):
        for perm in (
            "people.add_ppeissue",
            "people.change_ppeissue",
            "people.add_safetyinduction",
            "people.change_externalworkerprofile",
        ):
            assert has_perm_somewhere(user, perm), (user, perm)
    assert has_perm_somewhere(technician, "people.view_ppeissue")
    assert not has_perm_somewhere(technician, "people.add_ppeissue")
    assert not has_perm_somewhere(storekeeper, "people.view_ppeissue")
    # HSE : fiches professionnelles, jamais les données sensibles.
    assert has_perm_somewhere(hse, "people.view_employee")
    assert not has_perm_somewhere(hse, "people.view_emergencycontact")
    assert not has_perm_somewhere(hse, "work.view_labor_cost")
