import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import assets, classes
from apps.work.models import FailureCode, FailureLevel
from apps.work.services import failures

pytestmark = pytest.mark.django_db

URL = "/api/v1/failure-codes/"


def code(org, value):
    return FailureCode.objects.get(organisation=org, code=value)


def test_a_new_organisation_gets_the_default_library(org):
    rows = FailureCode.objects.filter(organisation=org)
    assert rows.count() == 110
    assert rows.filter(level=FailureLevel.CLASS).count() == 5
    assert rows.filter(level=FailureLevel.REMEDY).count() == 60
    remedy = code(org, "MEC-VIB-C1-R1")
    assert remedy.label_fr == "Remplacement du roulement"
    assert remedy.parent.code == "MEC-VIB-C1" and remedy.parent.parent.code == "MEC-VIB"
    failures.ensure_failure_codes(org)
    assert FailureCode.objects.filter(organisation=org).count() == 110


def test_a_child_takes_the_next_level(org):
    problem = failures.save_failure_code(
        FailureCode(organisation=org, parent=code(org, "MEC"), code="MEC-BRU", label_fr="Bruit")
    )
    assert problem.level == FailureLevel.PROBLEM


def test_a_remedy_has_no_child(org):
    with pytest.raises(ValidationError) as error:
        failures.save_failure_code(
            FailureCode(
                organisation=org, parent=code(org, "MEC-VIB-C1-R1"), code="X-1", label_fr="X"
            )
        )
    assert "parent" in error.value.message_dict


def test_a_duplicate_code_is_refused_whatever_the_case(org):
    with pytest.raises(ValidationError) as error:
        failures.save_failure_code(FailureCode(organisation=org, code="mec", label_fr="Doublon"))
    assert "code" in error.value.message_dict


def test_the_tree_follows_the_machine_family(org, machine):
    compressor = classes.create_class(
        organisation=org, kind="MACHINE_FAMILY", code="CMP", name="Compresseur"
    )
    limited = failures.save_failure_code(
        FailureCode(organisation=org, code="CMPX", label_fr="Spécifique compresseur"),
        asset_classes=[compressor],
    )
    codes = {row["code"] for row in failures.tree_for(org, asset=machine)}
    assert "MEC" in codes and limited.code not in codes
    other = assets.create_asset(
        site=machine.site,
        node_type="MACHINE",
        location=machine.location,
        asset_class=compressor,
        code="CP-01",
        name="Compresseur",
    )
    assert "CMPX" in {row["code"] for row in failures.tree_for(org, asset=other)}


def test_an_inactive_code_leaves_the_tree(org, machine):
    cause = code(org, "MEC-VIB-C2")
    cause.is_active = False
    failures.save_failure_code(cause)
    mechanical = next(row for row in failures.tree_for(org, asset=machine) if row["code"] == "MEC")
    vibrations = next(row for row in mechanical["children"] if row["code"] == "MEC-VIB")
    assert [row["code"] for row in vibrations["children"]] == ["MEC-VIB-C1"]


def test_check_chain_names_each_wrong_field(org, machine):
    compressor = classes.create_class(
        organisation=org, kind="MACHINE_FAMILY", code="CMP", name="Compresseur"
    )
    limited = failures.save_failure_code(
        FailureCode(organisation=org, code="CMPX", label_fr="Compresseur"),
        asset_classes=[compressor],
    )
    errors = failures.check_chain(
        limited, code(org, "ELE-DIS"), code(org, "MEC-VIB-C1"), code(org, "HYD-PRE-C1-R1"), machine
    )
    assert set(errors) == {"failure_class", "failure_problem", "failure_cause", "failure_remedy"}
    assert (
        failures.check_chain(
            code(org, "MEC"),
            code(org, "MEC-VIB"),
            code(org, "MEC-VIB-C1"),
            code(org, "MEC-VIB-C1-R1"),
            machine,
        )
        == {}
    )


def test_the_technician_reads_the_tree_and_the_planner_adds_a_problem(
    api_client, org, machine, technician_user, planner_user
):
    api_client.force_authenticate(technician_user)
    tree = api_client.get(f"{URL}tree/", {"asset": str(machine.id)})
    assert tree.status_code == 200
    assert len(tree.json()) == 5
    assert api_client.post(URL, {"code": "X", "label_fr": "X"}, format="json").status_code == 403
    api_client.force_authenticate(planner_user)
    response = api_client.post(
        URL,
        {"parent": str(code(org, "HYD").id), "code": "HYD-BRU", "label_fr": "Bruit de pompe"},
        format="json",
    )
    assert response.status_code == 201, response.json()
    assert response.json()["level"] == "PROBLEM"
