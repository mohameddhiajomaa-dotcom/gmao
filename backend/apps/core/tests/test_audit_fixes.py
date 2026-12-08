"""Défauts reportés corrigés (audit du 2026-11-17) : imports, numérotation, sites visibles."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.models import NumberingSequence, Site
from apps.core.rbac import accessible_sites
from apps.core.tests.factories import SiteFactory, UserFactory, grant

pytestmark = pytest.mark.django_db
URL = "/api/v1/imports/"


def csv_file(body: str, name="tiers.csv"):
    return SimpleUploadedFile(name, ("﻿" + body).encode("utf-8"), content_type="text/csv")


def test_43_an_unexpected_error_fails_the_import(api_client, admin, run_import, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("panne")

    monkeypatch.setattr("apps.core.services.imports.read_rows", boom)
    api_client.force_authenticate(admin)
    created = run_import(csv_file("Raison sociale;Types\nA;Réparateur\n"))
    job = api_client.get(f"{URL}{created.json()['id']}/").json()
    assert job["status"] == "FAILED"
    assert job["errors"][0]["message"].startswith("Erreur inattendue")


def test_14_import_file_size_is_limited(api_client, admin, settings):
    settings.IMPORT_MAX_SIZE = 10
    api_client.force_authenticate(admin)
    response = api_client.post(
        URL,
        {"resource": "suppliers", "file": csv_file("Raison sociale;Types\nA;Réparateur\n")},
        format="multipart",
    )
    assert response.status_code == 400
    assert "file" in response.json()["errors"]


def test_15_an_account_without_organisation_cannot_import(api_client):
    user = UserFactory(organisation=None, is_superuser=True, is_staff=True)
    api_client.force_authenticate(user)
    response = api_client.post(
        URL,
        {"resource": "suppliers", "file": csv_file("Raison sociale;Types\nA;Réparateur\n")},
        format="multipart",
    )
    assert response.status_code == 400


def test_2_no_organisation_means_no_site(org):
    SiteFactory(organisation=org)
    user = UserFactory(organisation=None)
    grant(user, "technician")
    assert Site.objects.exists()
    assert list(accessible_sites(user)) == []


def test_10_site_token_refused_for_siteless_numbering(api_client, admin, org):
    api_client.force_authenticate(admin)
    sequence = NumberingSequence.objects.get(
        organisation=org, object_type="ITEM", site__isnull=True, scope_key=""
    )
    response = api_client.patch(
        f"/api/v1/numbering-sequences/{sequence.pk}/",
        {"pattern": "ART-{SITE}-{SEQ:5}"},
        format="json",
    )
    assert response.status_code == 400
