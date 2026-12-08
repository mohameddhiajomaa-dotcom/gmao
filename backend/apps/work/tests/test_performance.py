"""Nombre de requêtes des listes : il ne doit pas croître avec le nombre de lignes (audit)."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

pytestmark = pytest.mark.django_db


def count(api_client, url):
    with CaptureQueriesContext(connection) as context:
        response = api_client.get(url)
    assert response.status_code == 200, response.json()
    return len(context.captured_queries)


def test_audit_51_work_order_list_does_not_grow_with_rows(
    api_client, manager_user, make_wo, component, line
):
    api_client.force_authenticate(manager_user)
    for index in range(3):
        make_wo(title=f"OT {index}", asset=component)
    few = count(api_client, "/api/v1/work-orders/?page_size=100")
    for index in range(12):
        make_wo(title=f"OT bis {index}", asset=component if index % 2 else None, location=line)
    many = count(api_client, "/api/v1/work-orders/?page_size=100")
    assert many - few <= 2, (few, many)
