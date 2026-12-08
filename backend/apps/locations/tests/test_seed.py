import pytest

from apps.core.seed import seed_core
from apps.locations.models import Location
from apps.locations.seed import seed_locations

pytestmark = pytest.mark.django_db


@pytest.fixture
def org():
    return seed_core("Demo-2026!")  # organisation, sites SFX et SOU


def test_the_location_seed_builds_three_buildings_and_is_idempotent(org):
    seed_locations(org)
    summary = seed_locations(org)
    locations = Location.objects.filter(site__organisation=org)
    assert locations.filter(location_type="BUILDING").count() == 3
    assert summary == f"{locations.count()} emplacements"
    post = locations.get(code="A-E1-P1")
    assert [a.code for a in Location.objects.filter(id__in=post.ancestor_ids)] != []
    assert len(post.ancestor_ids) == 4  # BAT-A › A-N0 › A-EMB › A-E1
    assert locations.get(code="C-N-1").floor_number == -1
