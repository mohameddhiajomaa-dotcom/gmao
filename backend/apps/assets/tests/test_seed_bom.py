import pytest
from django.db.models import Q

from apps.assets.models import Asset, BomLine, MachineTemplate, TemplateBomLine
from apps.assets.seed import seed_assets, seed_bom, seed_templates
from apps.core.seed import seed_core
from apps.inventory.models import Item
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations

pytestmark = pytest.mark.django_db


def test_the_bom_seed(capsys):
    """Un seul test : le jeu complet est coûteux à construire."""
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_templates):
        seeder(org)
    first = seed_bom(org)
    count = BomLine.objects.count()
    assert seed_bom(org) == first  # idempotent
    assert BomLine.objects.count() == count
    assert first.endswith("3 articles à revoir")

    machines = Asset.objects.filter(node_type="MACHINE").exclude(status="DECOMMISSIONED")
    assert machines.filter(bom_lines__isnull=False).distinct().count() >= 40

    # Les 150 articles « avec nomenclatures » de la SPEC, outillage excepté.
    unused = (
        Item.objects.filter(organisation=org)
        .exclude(category__code="OUT")
        .exclude(Q(bom_lines__isnull=False) | Q(spare_for__isnull=False))
    )
    assert list(unused.values_list("name", flat=True)) == []
    assert not BomLine.objects.filter(item__category__code="OUT").exists()

    # Cas d'école : la presse Schuler et son roulement « constructeur ».
    line = BomLine.objects.get(asset__code="PR-400", position_ref="A-12")
    assert (line.item.name, line.installed_quantity) == (
        "Roulement à billes 6205-2RS 25x52x15",
        4,
    )
    assert line.item.references.filter(reference="0815-4471").exists()

    # Règle 12 : la presse PM-80 réformée laisse ses trois articles propres « à revoir ».
    flagged = Item.objects.filter(review_status="TO_REVIEW")
    assert sorted(item.name for item in flagged) == [
        "Accouplement à griffes PM-80",
        "Carte d'axe PM-80",
        "Vérin de bridage Ø80 PM-80",
    ]
    assert all("PM-80" in item.review_reason for item in flagged)

    robot = MachineTemplate.objects.get(code="ROB-KR210", version=2)
    assert TemplateBomLine.objects.filter(template=robot).exists()
    assert robot.nodes.filter(spare_item__isnull=False).exists()
