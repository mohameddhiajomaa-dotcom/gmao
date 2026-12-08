"""Lot 22.1 (E77) : AMDEC — lignes, criticité, validation, révisions, règles de gel."""

from datetime import date

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.reliability.models import ActionStatus, FmeaStatus
from apps.reliability.services import fmeas

pytestmark = pytest.mark.django_db


@pytest.fixture
def fmea(machine, methods):
    return fmeas.create(
        user=methods, title="Presse 400 t", asset=machine, team="Méthodes, maintenance"
    )


def _line(fmea, user, **fields):
    data = {
        "function": "Entraîner le coulisseau",
        "failure_mode": "Échauffement du moteur",
        "effect": "Arrêt de la presse",
        "cause": "Ventilation encrassée",
        "detection_means": "Ronde hebdomadaire",
        "severity": 2,
        "occurrence": 3,
        "detection": 2,
        "recommended_action": "Nettoyer la ventilation tous les mois",
    }
    data.update(fields)
    return fmeas.save_line(fmea, user=user, **data)


def test_criticality_is_g_times_f_times_d(fmea, methods):
    assert fmea.code.startswith("AMDEC-") and fmea.revision == 1
    assert fmea.site_id == fmea.asset.site_id
    line = _line(fmea, methods, severity=2, occurrence=3, detection=4)
    assert line.criticality == 24 and line.sequence == 1
    line = fmeas.save_line(
        fmea, user=methods, line=line, severity_after=1, occurrence_after=2, detection_after=4
    )
    assert line.criticality_after == 8
    second = _line(fmea, methods, severity=None)
    assert second.sequence == 2 and second.criticality is None


def test_rating_outside_scale_refused(fmea, methods):
    with pytest.raises(ValidationError):
        _line(fmea, methods, severity=5)
    with pytest.raises(ValidationError):
        _line(fmea, methods, detection=0)


def test_failure_code_fills_the_mode(fmea, methods, leak):
    line = _line(fmea, methods, failure_code=leak, failure_mode="")
    assert line.failure_mode == "Fuite"


def test_validated_freezes_analysis_but_not_tracking(fmea, methods, technician):
    line = _line(fmea, methods)
    fmeas.validate(fmea, user=methods)
    fmea.refresh_from_db()
    assert fmea.status == FmeaStatus.VALIDATED and fmea.validated_by == methods
    with pytest.raises(BusinessRuleError):
        fmeas.save_line(fmea, user=methods, line=line, effect="Autre effet")
    with pytest.raises(BusinessRuleError):
        fmeas.save_line(fmea, user=methods, line=line, severity=4)
    with pytest.raises(BusinessRuleError):
        _line(fmea, methods)
    with pytest.raises(BusinessRuleError):
        fmeas.delete_line(line, user=methods)
    line = fmeas.save_line(
        fmea,
        user=methods,
        line=line,
        action_owner=technician,
        action_due_on=date(2026, 12, 15),
        action_status=ActionStatus.IN_PROGRESS,
        severity_after=1,
        occurrence_after=1,
        detection_after=2,
    )
    assert line.action_owner == technician and line.criticality_after == 2


def test_validate_needs_rated_lines_and_actions_above_threshold(fmea, methods):
    with pytest.raises(ValidationError):
        fmeas.validate(fmea, user=methods)
    line = _line(fmea, methods, severity=None)
    with pytest.raises(ValidationError):
        fmeas.validate(fmea, user=methods)
    fmeas.save_line(
        fmea, user=methods, line=line, severity=3, occurrence=2, detection=2, recommended_action=""
    )
    with pytest.raises(ValidationError, match="action"):
        fmeas.validate(fmea, user=methods)
    fmeas.save_line(fmea, user=methods, line=line, severity=1, occurrence=2, detection=2)
    assert fmeas.validate(fmea, user=methods).status == FmeaStatus.VALIDATED


def test_new_revision_copies_then_archives_previous_on_validation(fmea, methods):
    _line(fmea, methods)
    _line(fmea, methods, function="Guider le coulisseau", severity=1)
    first = fmeas.validate(fmea, user=methods)
    draft = fmeas.new_revision(first, user=methods)
    assert (draft.code, draft.revision, draft.status) == (first.code, 2, FmeaStatus.DRAFT)
    assert draft.lines.count() == 2
    with pytest.raises(BusinessRuleError):
        fmeas.new_revision(first, user=methods)
    first.refresh_from_db()
    assert first.status == FmeaStatus.VALIDATED
    fmeas.validate(draft, user=methods)
    first.refresh_from_db()
    assert first.status == FmeaStatus.ARCHIVED
    with pytest.raises(BusinessRuleError):
        fmeas.save_line(first, user=methods, line=first.lines.first(), action_status="DONE")


def test_second_draft_for_same_target_refused(fmea, machine, methods):
    with pytest.raises(BusinessRuleError):
        fmeas.create(user=methods, title="Doublon", asset=machine)


def test_generic_fmea_write_needs_all_sites_role(make_member, site, machine, motor_type, methods):
    generic = fmeas.create(user=methods, title="Moteurs", asset_class=motor_type)
    assert generic.site_id is None
    local_planner = make_member("planner", site)
    machine_fmea = fmeas.create(user=methods, title="Presse", asset=machine)
    assert fmeas.can_write(local_planner, machine_fmea)
    assert not fmeas.can_write(local_planner, generic)
    assert fmeas.can_write(methods, generic)
    assert fmeas.can_access(local_planner, generic, write=False)


def test_failure_modes_of_a_component_merge_own_and_generic(component, motor_type, methods):
    own = fmeas.create(user=methods, title="Moteur principal", asset=component)
    _line(own, methods, failure_mode="Roulement grippé")
    generic = fmeas.create(user=methods, title="Moteurs", asset_class=motor_type)
    _line(generic, methods, failure_mode="Bobinage en court-circuit", severity=1)
    draft_only = fmeas.failure_modes(component)
    assert [row["failure_mode"] for row in draft_only] == ["Roulement grippé"]
    fmeas.validate(generic, user=methods)
    rows = fmeas.failure_modes(component)
    assert [(row["failure_mode"], row["source"]) for row in rows] == [
        ("Roulement grippé", "OWN"),
        ("Bobinage en court-circuit", "TYPE"),
    ]
    assert rows[0]["criticality"] == 12 and rows[0]["band"] == "WATCH"


def test_create_refused_when_target_has_a_validated_fmea(fmea, machine, methods):
    _line(fmea, methods)
    fmeas.validate(fmea, user=methods)
    with pytest.raises(BusinessRuleError, match="Nouvelle révision"):
        fmeas.create(user=methods, title="Seconde analyse", asset=machine)
