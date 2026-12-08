import pytest
from django.core.management import call_command

from apps.assets.models import Asset, AssetMovement, AssetSupplier, MachineTemplate
from apps.assets.seed import seed_assets, seed_templates
from apps.core.seed import seed_core
from apps.locations.seed import seed_locations

pytestmark = pytest.mark.django_db


@pytest.fixture
def org():
    return seed_core("Demo-2026!")  # organisation, sites SFX et SOU, tiers de démonstration


def test_the_asset_seed_creates_39_machines_with_components(org):
    seed_locations(org)
    seed_assets(org)
    summary = seed_assets(org)
    machines = Asset.objects.filter(site__organisation=org, node_type="MACHINE")
    components = Asset.objects.filter(site__organisation=org).exclude(node_type="MACHINE")
    assert machines.count() == 39
    assert components.count() >= 200
    assert summary == f"39 machines ({components.count()} composants)"
    assert set(machines.values_list("criticality", flat=True)) == {"A", "B", "C"}
    assert machines.get(code="PR-630").status == "BROKEN_DOWN"
    assert machines.get(code="PM-80").status == "DECOMMISSIONED"
    assert Asset.objects.get(code="PM-80-GM01-M1").status == "DECOMMISSIONED"
    assert AssetMovement.objects.filter(asset__code="CV-02").count() == 1
    assert machines.get(code="CV-02").location.code == "B-S1"
    pr400 = machines.get(code="PR-400")
    assert (pr400.manufacturer.name, pr400.location.code) == ("Schuler Pressen GmbH", "A-E1-P1")
    assert AssetSupplier.objects.filter(asset=pr400, role="AFTER_SALES").exists()
    assert pr400.attributes["force_t"] == 400


def test_seed_demo_reports_every_app(capsys, settings):
    settings.DEMO_PASSWORD = "Demo-2026!"
    call_command("seed_demo")
    out = capsys.readouterr().out
    assert "emplacements" in out and "39 machines" in out


def test_the_template_seed_reaches_60_machines(org):
    for seeder in (seed_locations, seed_assets, seed_templates, seed_templates):
        summary = seeder(org)
    machines = Asset.objects.filter(site__organisation=org, node_type="MACHINE")
    assert machines.count() == 60
    assert summary == "4 modèles de machine (21 machines créées depuis un modèle, 60 au total)"
    assert MachineTemplate.objects.get(code="ROB-KR210", version=1).status == "OBSOLETE"
    assert MachineTemplate.objects.get(code="ROB-KR210", version=2).status == "ACTIVE"
    assert Asset.objects.filter(template__code="ROB-KR210", template_version=1).count() == 4
    assert Asset.objects.filter(template__code="ROB-KR210", template_version=2).count() == 8
    assert Asset.objects.filter(code="RS-21-TO2").exists()
    assert not Asset.objects.filter(code="RS-31-TO2").exists()  # copie figée de la v1
    assert MachineTemplate.objects.get(code="FOU-TT").status == "DRAFT"
    assert machines.get(code="CU-11").template.code == "CNC-DMU50"
    assert machines.get(code="RS-21").criticality == "B"
