import pytest


@pytest.mark.django_db
def test_openapi_schema_lists_the_api_routes(api_client):
    response = api_client.get("/api/schema/", {"format": "json"})

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/auth/login/" in paths
    assert "/api/v1/me/" in paths
    assert "/api/v1/sites/" in paths
