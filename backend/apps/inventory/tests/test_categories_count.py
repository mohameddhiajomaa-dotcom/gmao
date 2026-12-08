"""Nombre d'articles par famille (bloc 5.3, E66) : la famille compte ceux de ses sous-familles."""

import pytest

pytestmark = pytest.mark.django_db


def test_items_count_per_family_and_subfamily(
    api_client, admin, mechanical, bearings, bearing, grease
):
    api_client.force_authenticate(admin)
    response = api_client.get("/api/v1/item-categories/", {"page_size": 100})
    assert response.status_code == 200, response.content
    counts = {row["full_code"]: row["items_count"] for row in response.json()["results"]}
    assert counts[mechanical.full_code] == 2
    assert counts[bearings.full_code] == 1
