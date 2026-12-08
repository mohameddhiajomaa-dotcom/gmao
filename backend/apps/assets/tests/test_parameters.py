"""Paramétrage machine (lot 18) : règle 4, recettes, modèles, relevés, programmes."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.assets.models import (
    ControllerProgram,
    MachineParameter,
    ParameterChange,
    Product,
    TemplateParameter,
)
from apps.assets.services import parameters as services
from apps.assets.services import readings
from apps.common.exceptions import BusinessRuleError
from apps.core.models import Notification

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def manager(make_member, site):
    return make_member("maintenance_manager", site)


@pytest.fixture
def planner(make_member, site):
    return make_member("planner", site)


@pytest.fixture
def technician(make_member, site):
    return make_member("technician", site)


def parameter(machine, code="TEMP", *, critical=False, action="ALERT"):
    return MachineParameter.objects.create(
        asset=machine,
        code=code,
        name="Température du moule",
        category="PROCESS",
        nominal_value=D(140),
        min_value=D(135),
        max_value=D(145),
        is_critical=critical,
        deviation_action=action,
    )


def test_non_critical_change_is_applied_and_logged(machine, technician):
    row = parameter(machine)
    change = services.request_change(
        row, field="NOMINAL", new_value=D(142), reason="Nouveau moule", user=technician
    )
    row.refresh_from_db()
    assert change.status == "APPLIED"
    assert (change.old_value, row.nominal_value, row.version) == (D(140), D(142), 2)
    with pytest.raises(ValidationError):
        services.request_change(row, field="NOMINAL", new_value=D(143), reason=" ", user=technician)
    with pytest.raises(ValidationError):  # nominale au-dessus du maximum
        services.request_change(row, field="NOMINAL", new_value=D(150), reason="x", user=technician)


def test_critical_change_waits_for_another_approver(machine, technician, manager, planner):
    row = parameter(machine, critical=True)
    change = services.request_change(
        row, field="MAX", new_value=D(147), reason="Essai matière", user=technician
    )
    row.refresh_from_db()
    assert change.status == "PENDING_APPROVAL" and row.max_value == D(145)
    assert Notification.objects.filter(recipient=manager, event_type="APPROVAL_REQUIRED").exists()
    with pytest.raises(BusinessRuleError):  # une seule demande en attente par champ
        services.request_change(row, field="MAX", new_value=D(148), reason="x", user=planner)
    with pytest.raises(PermissionDenied):
        services.approve(change, user=technician)
    services.approve(change, user=manager, comment="OK")
    row.refresh_from_db()
    assert row.max_value == D(147)
    own = services.request_change(row, field="MIN", new_value=D(134), reason="x", user=manager)
    with pytest.raises(BusinessRuleError):  # pas d'approbation de sa propre demande
        services.approve(own, user=manager)
    with pytest.raises(ValidationError):
        services.reject(own, user=planner, comment="")
    services.reject(own, user=planner, comment="Hors procédé")
    row.refresh_from_db()
    assert row.min_value == D(135)


def test_recipes_revisions_and_activation(org, machine, manager, technician):
    temp = parameter(machine, critical=True)
    speed = parameter(machine, "SPEED")
    product = Product.objects.create(organisation=org, code="P-X", name="Produit X")
    draft = services.create_recipe(machine, product, user=manager)
    assert draft.values.count() == 2
    services.set_recipe_value(draft, temp, nominal=D(138), minimum=D(133), maximum=D(143))
    with pytest.raises(PermissionDenied):  # paramètre critique touché
        services.activate_recipe(draft, user=technician, reason="x")
    with pytest.raises(ValidationError):
        services.activate_recipe(draft, user=manager, reason="")
    active = services.activate_recipe(draft, user=manager, reason="Produit X")
    assert active.status == "ACTIVE"
    assert ParameterChange.objects.filter(recipe=active, parameter=temp).count() == 3
    second = services.create_recipe(machine, product, user=manager)
    assert second.revision == 2
    assert second.values.get(parameter=temp).nominal_value == D(138)
    services.set_recipe_value(second, speed, nominal=D(150), minimum=None, maximum=None)
    services.activate_recipe(second, user=technician, reason="Vitesse")  # non critique
    active.refresh_from_db()
    assert active.status == "ARCHIVED"


def test_template_parameters_are_copied(active, site, org):
    from apps.assets.services import templates

    TemplateParameter.objects.create(
        template=active, code="PRESS", name="Pression", category="PROCESS", nominal_value=D(6)
    )
    node = active.nodes.get(code_suffix="-M1")
    TemplateParameter.objects.create(
        template=active,
        node=node,
        code="RPM",
        name="Vitesse",
        category="MECHANICAL",
        nominal_value=D(1500),
        is_critical=True,
    )
    machine = templates.instantiate(active, site=site, code="RB-09", attributes={"axes": 6})
    assert machine.parameters.get().code == "PRESS"
    motor = machine.children.get(code="RB-09-M1")
    assert motor.parameters.get().is_critical
    copy = templates.new_version(active)
    assert copy.parameters.filter(node__code_suffix="-M1").count() == 1


def test_readings_alert_and_single_request(org, machine, technician, manager):
    row = parameter(machine, critical=True, action="ALERT_AND_WR")
    ok = readings.record_reading(row, "145", user=technician)
    assert ok.status == "IN_TOLERANCE"  # borne incluse
    late = readings.record_reading(row, "150,5", user=technician)
    assert late.status == "OUT_OF_TOLERANCE" and late.work_request is not None
    assert late.work_request.urgency == "URGENT"
    again = readings.record_reading(row, "151", user=technician)
    assert again.work_request_id == late.work_request_id
    assert Notification.objects.filter(recipient=manager, event_type="ALERT_RAISED").count() == 2
    loose = MachineParameter.objects.create(
        asset=machine, code="FREE", name="Libre", category="PROCESS", nominal_value=D(1)
    )
    assert readings.record_reading(loose, "999", user=technician).status == "IN_TOLERANCE"
    with pytest.raises(ValidationError):
        readings.record_reading(
            row, "1", user=technician, read_at=timezone.now() + timedelta(days=1)
        )


def test_reading_uses_the_active_recipe(org, machine, manager, technician):
    row = parameter(machine)
    product = Product.objects.create(organisation=org, code="P-Y", name="Produit Y")
    recipe = services.create_recipe(machine, product, user=manager)
    services.set_recipe_value(recipe, row, nominal=D(120), minimum=D(115), maximum=D(125))
    services.activate_recipe(recipe, user=manager, reason="Y")
    reading = readings.record_reading(row, "121", user=technician, product=product)
    assert (reading.status, reading.reference_value, reading.recipe_id) == (
        "IN_TOLERANCE",
        D(120),
        recipe.pk,
    )
    assert readings.record_reading(row, "121", user=technician).status == "OUT_OF_TOLERANCE"


def test_csv_import_reports_bad_lines(org, machine, technician):
    parameter(machine)
    report = readings.import_readings(
        machine,
        "code;valeur;date;produit\nTEMP;141;2026-11-10;\nNOPE;1;;\nTEMP;abc;;\n"
        "TEMP;139;2026-11-11 08:00;\n",
        user=technician,
    )
    assert report["created"] == 2
    assert [error["line"] for error in report["errors"]] == [3, 4]


def test_program_versions(org, site, machine, manager):
    from django.contrib.contenttypes.models import ContentType

    from apps.core.models import Document

    def document(content: bytes):
        return Document.objects.create(
            organisation=org,
            site=site,
            content_type=ContentType.objects.get_for_model(machine),
            object_id=machine.pk,
            kind="PLC_BACKUP",
            title="Sauvegarde",
            file=ContentFile(content, name="backup.zap16"),
            original_name="backup.zap16",
            mime_type="application/octet-stream",
            size_bytes=len(content),
        )

    first = readings.save_program(
        ControllerProgram(
            asset=machine,
            program_type="PLC",
            device="S7-1500",
            version_label="V1.0",
            backup_document=document(b"v1"),
            backed_up_at=timezone.now(),
        ),
        user=manager,
    )
    assert len(first.checksum_sha256) == 64
    second = readings.save_program(
        ControllerProgram(
            asset=machine,
            program_type="PLC",
            device="s7-1500",
            version_label="V1.1",
            backup_document=document(b"v2"),
            backed_up_at=timezone.now(),
        ),
        user=manager,
    )
    first.refresh_from_db()
    assert (first.is_current, second.is_current) == (False, True)
    assert first.checksum_sha256 != second.checksum_sha256
