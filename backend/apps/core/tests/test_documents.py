import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.models import Company, Document
from apps.core.tests.factories import OrganisationFactory, SiteFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/documents/"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
EXE = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff\x00\x00" + b"\x00" * 64


@pytest.fixture
def company(org):
    return Company.objects.create(
        organisation=org, code="TI-00001", name="Schuler", types=["MACHINE_BUILDER"]
    )


def upload(api_client, target, content=PDF, name="notice.pdf", **extra):
    file = SimpleUploadedFile(name, content, content_type="application/pdf")
    data = {"target": target, "kind": "CATALOGUE", "title": "Catalogue 2026", "file": file, **extra}
    return api_client.post(URL, data, format="multipart")


def test_a_buyer_attaches_a_pdf_to_a_company(api_client, company, make_member):
    api_client.force_authenticate(make_member("buyer"))

    response = upload(api_client, f"core.company:{company.id}")

    assert response.status_code == 201
    document = Document.objects.get()
    assert (document.mime_type, document.original_name) == ("application/pdf", "notice.pdf")
    assert document.file.name.endswith(".pdf") and "notice" not in document.file.name


def test_a_renamed_executable_is_refused(api_client, company, admin):
    api_client.force_authenticate(admin)
    response = upload(api_client, f"core.company:{company.id}", content=EXE, name="facture.pdf")
    assert response.json()["errors"]["file"] == ["Type de fichier non autorisé."]


def test_a_file_over_the_size_limit_is_refused(api_client, company, admin, settings):
    settings.DOCUMENT_MAX_SIZE = 10
    api_client.force_authenticate(admin)
    response = upload(api_client, f"core.company:{company.id}")
    assert response.json()["errors"]["file"] == ["Fichier trop volumineux (10 octets au maximum)."]


def test_documents_are_listed_for_their_target_only(api_client, org, company, admin):
    other = Company.objects.create(
        organisation=org, code="TI-00002", name="Autre", types=["CARRIER"]
    )
    api_client.force_authenticate(admin)
    upload(api_client, f"core.company:{company.id}")
    upload(api_client, f"core.company:{other.id}", title="Autre")

    results = api_client.get(URL, {"target": f"core.company:{company.id}"}).json()["results"]

    assert [r["title"] for r in results] == ["Catalogue 2026"]


def test_a_document_of_another_organisation_is_hidden(api_client, admin):
    foreign = Company.objects.create(
        organisation=OrganisationFactory(), code="X", name="X", types=["CARRIER"]
    )
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"target": f"core.company:{foreign.id}"}).status_code == 404
    assert upload(api_client, f"core.company:{foreign.id}").status_code == 404


def test_a_reader_cannot_attach_a_document(api_client, company, make_member):
    api_client.force_authenticate(make_member("storekeeper"))
    assert upload(api_client, f"core.company:{company.id}").status_code == 403


def test_a_site_document_needs_access_to_that_site(api_client, org, make_member):
    sfx, sou = SiteFactory(organisation=org), SiteFactory(organisation=org)
    api_client.force_authenticate(make_member("technician", site=sfx))
    assert api_client.get(URL, {"target": f"core.site:{sou.id}"}).status_code == 404


def test_the_download_returns_the_original_file(api_client, company, admin):
    api_client.force_authenticate(admin)
    document_id = upload(api_client, f"core.company:{company.id}").json()["id"]

    response = api_client.get(f"{URL}{document_id}/download/")

    assert response.status_code == 200
    assert b"".join(response.streaming_content) == PDF
    assert 'filename="notice.pdf"' in response["Content-Disposition"]


def test_deleting_a_document_is_a_soft_delete(api_client, company, admin):
    api_client.force_authenticate(admin)
    document_id = upload(api_client, f"core.company:{company.id}").json()["id"]

    assert api_client.delete(f"{URL}{document_id}/").status_code == 204
    assert Document.all_objects.get(pk=document_id).deleted_at is not None


def test_the_target_parameter_is_required(api_client, admin):
    api_client.force_authenticate(admin)
    assert api_client.get(URL).json()["errors"]["target"] == [
        "Précisez l'objet (target=app.modèle:id)."
    ]
