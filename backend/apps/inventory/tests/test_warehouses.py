import pytest
from django.core.exceptions import ValidationError

from apps.core.tests.factories import SiteFactory
from apps.inventory.models import Bin, Warehouse
from apps.inventory.services import warehouses

pytestmark = pytest.mark.django_db


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org, code="SFX")


@pytest.fixture
def store(site):
    return warehouses.save_warehouse(
        Warehouse(site=site, code="mag-sfx", name="Magasin central"), user=None
    )


def test_code_in_capitals_and_unique(org, site, store):
    assert store.code == "MAG-SFX"
    other = SiteFactory(organisation=org, code="SOU")
    with pytest.raises(ValidationError) as error:
        warehouses.save_warehouse(Warehouse(site=other, code="Mag-Sfx", name="Doublon"), user=None)
    assert error.value.message_dict["code"] == ["Ce code existe déjà."]


def test_one_default_warehouse_per_site(site, store):
    store.is_default = True
    warehouses.save_warehouse(store, user=None)
    second = warehouses.save_warehouse(
        Warehouse(site=site, code="MAG-ELE", name="Atelier électrique", is_default=True), user=None
    )
    store.refresh_from_db()
    assert second.is_default and not store.is_default
    assert warehouses.default_warehouse(site) == second


def test_bin_code_is_computed(store):
    full = warehouses.save_bin(
        Bin(warehouse=store, aisle="a", rack="03", level="02", slot="04"), user=None
    )
    short = warehouses.save_bin(Bin(warehouse=store, aisle="b", rack="01", level="01"), user=None)
    assert (full.code, short.code) == ("A-03-02-04", "B-01-01")


def test_bin_duplicate_refused(store):
    warehouses.save_bin(Bin(warehouse=store, aisle="A", rack="01", level="01"), user=None)
    with pytest.raises(ValidationError) as error:
        warehouses.save_bin(Bin(warehouse=store, aisle="a", rack="01", level="01"), user=None)
    assert error.value.message_dict["code"] == ["Cet emplacement existe déjà."]


def test_generate_bins(store):
    assert (
        warehouses.generate_bins(store, aisles="A-C", racks=4, levels=3, slots=0, user=None) == 36
    )
    assert warehouses.generate_bins(store, aisles="A-C", racks=4, levels=3, slots=0, user=None) == 0
    codes = set(store.bins.values_list("code", flat=True))
    assert len(codes) == 36
    assert {"A-01-01", "C-04-03"} <= codes


def test_generate_bins_refuses_a_bad_range(store):
    with pytest.raises(ValidationError) as error:
        warehouses.generate_bins(store, aisles="C-A", racks=1, levels=1, slots=0, user=None)
    assert "aisles" in error.value.message_dict


def test_storekeeper_creates_technician_reads(api_client, make_member, site, store):
    api_client.force_authenticate(make_member("storekeeper", site))
    response = api_client.post(
        "/api/v1/warehouses/",
        {"site": str(site.pk), "code": "mag-2", "name": "Annexe"},
        format="json",
    )
    assert response.status_code == 201, response.data
    assert response.json()["code"] == "MAG-2"
    api_client.force_authenticate(make_member("technician", site))
    assert api_client.get("/api/v1/warehouses/").json()["count"] == 2
    response = api_client.post(
        "/api/v1/warehouses/", {"site": str(site.pk), "code": "mag-3", "name": "X"}, format="json"
    )
    assert response.status_code == 403


def test_generate_bins_api(api_client, make_member, site, store):
    api_client.force_authenticate(make_member("storekeeper", site))
    response = api_client.post(
        f"/api/v1/warehouses/{store.pk}/bins/generate/",
        {"aisles": "A-B", "racks": 2, "levels": 2, "slots": 0},
        format="json",
    )
    assert response.status_code == 200, response.data
    assert response.json() == {"created": 8}
    assert api_client.get(f"/api/v1/warehouses/{store.pk}/bins/").json()["count"] == 8
