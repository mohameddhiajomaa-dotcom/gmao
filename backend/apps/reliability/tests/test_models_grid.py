"""Lot 22.1 (E77) : modèles de l'AMDEC, grille de l'organisation, droits."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.core.rbac import has_perm_somewhere
from apps.reliability.models import Fmea
from apps.reliability.services import grid as grids

pytestmark = pytest.mark.django_db


def test_default_grid_is_one_to_four_with_thresholds_12_and_27(org):
    grid = grids.for_organisation(org)
    for scale in (grid.severity_scale, grid.occurrence_scale, grid.detection_scale):
        assert [row["level"] for row in scale] == [1, 2, 3, 4]
        assert all(row["label"] for row in scale)
    assert (grid.acceptable_threshold, grid.critical_threshold) == (12, 27)
    assert grids.for_organisation(org).pk == grid.pk
    assert grids.max_criticality(grid) == 64


def test_band_colours(org):
    grid = grids.for_organisation(org)
    assert grids.band(grid, 11) == "OK"
    assert grids.band(grid, 12) == "WATCH"
    assert grids.band(grid, 26) == "WATCH"
    assert grids.band(grid, 27) == "CRITICAL"
    assert grids.band(grid, None) == ""


def test_grid_refuses_shrinking_below_used_rating(org, machine, make_fmea, rated_line, methods):
    grid = grids.for_organisation(org)
    rated_line(make_fmea(asset=machine), g=4, f=1, d=1)
    shorter = grid.severity_scale[:3]
    with pytest.raises(ValidationError, match="gravité"):
        grids.save_grid(
            grid,
            user=methods,
            severity_scale=shorter,
            occurrence_scale=grid.occurrence_scale,
            detection_scale=grid.detection_scale,
            acceptable_threshold=12,
            critical_threshold=27,
        )
    longer = [*grid.occurrence_scale, {"level": 5, "label": "Permanente", "description": ""}]
    saved = grids.save_grid(
        grid,
        user=methods,
        severity_scale=grid.severity_scale,
        occurrence_scale=longer,
        detection_scale=grid.detection_scale,
        acceptable_threshold=12,
        critical_threshold=40,
    )
    assert grids.max_criticality(saved) == 80


def test_grid_thresholds_and_levels_must_fit(org, methods):
    grid = grids.for_organisation(org)
    common = {
        "severity_scale": grid.severity_scale,
        "occurrence_scale": grid.occurrence_scale,
        "detection_scale": grid.detection_scale,
    }
    with pytest.raises(ValidationError):
        grids.save_grid(
            grid, user=methods, acceptable_threshold=30, critical_threshold=20, **common
        )
    with pytest.raises(ValidationError):
        grids.save_grid(
            grid, user=methods, acceptable_threshold=12, critical_threshold=65, **common
        )
    with pytest.raises(ValidationError):
        grids.save_grid(
            grid,
            user=methods,
            acceptable_threshold=12,
            critical_threshold=27,
            **{**common, "detection_scale": [{"level": 1, "label": "Seul", "description": ""}]},
        )


def test_one_draft_and_one_validated_per_target(machine, motor_type, make_fmea):
    make_fmea(asset=machine, status="DRAFT")
    make_fmea(asset=machine, status="VALIDATED", code="AMDEC-00002")
    make_fmea(asset=machine, status="ARCHIVED", code="AMDEC-00003")
    make_fmea(asset=machine, status="ARCHIVED", code="AMDEC-00004")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_fmea(asset=machine, status="DRAFT", code="AMDEC-00005")
    make_fmea(asset_class=motor_type, status="VALIDATED", code="AMDEC-00006")
    with pytest.raises(IntegrityError), transaction.atomic():
        make_fmea(asset_class=motor_type, status="VALIDATED", code="AMDEC-00007")


def test_fmea_has_exactly_one_target(org, machine, motor_type):
    with pytest.raises(IntegrityError), transaction.atomic():
        Fmea.objects.create(organisation=org, code="X", title="Sans cible")
    with pytest.raises(IntegrityError), transaction.atomic():
        Fmea.objects.create(
            organisation=org, code="Y", title="Deux cibles", asset=machine, asset_class=motor_type
        )


def test_permissions_by_role(methods, make_member, site):
    leader = make_member("team_leader", site)
    storekeeper = make_member("storekeeper", site)
    assert has_perm_somewhere(methods, "reliability.add_fmea")
    assert has_perm_somewhere(methods, "reliability.change_fmeagrid")
    assert has_perm_somewhere(leader, "reliability.view_fmea")
    assert not has_perm_somewhere(leader, "reliability.add_fmea")
    assert not has_perm_somewhere(storekeeper, "reliability.view_fmea")
