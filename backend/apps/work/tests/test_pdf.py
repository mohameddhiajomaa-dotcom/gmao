import pytest

from apps.core.models import LookupValue
from apps.work.models import BaseState, LotoStep
from apps.work.services import closure, orders, pdf, safety, tasks

pytestmark = pytest.mark.django_db
S = BaseState
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa75\x81\x84"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture
def prepared(org, make_wo, manager_user):
    wo = make_wo(requires_loto=True, description="Fuite importante côté opérateur")
    tasks.add_task(wo, user=manager_user, description="Remplacer les joints du vérin")
    tasks.add_task(
        wo,
        user=manager_user,
        description="Mesurer la pression",
        result_type="MEASURE",
        expected_min=180,
        expected_max=220,
    )
    safety.save_loto_step(
        LotoStep(work_order=wo, phase="LOCK", isolation_point="Sectionneur Q1"), user=manager_user
    )
    gloves = LookupValue.objects.get(organisation=org, domain="ppe", code="GANTS")
    wo = orders.update_work_order(wo, expected_version=wo.version, user=manager_user, ppe=[gloves])
    return wo


def test_the_html_carries_the_work_order(prepared):
    html = pdf.work_order_html(prepared)
    for text in (
        prepared.code,
        "Fuite d&#x27;huile vérin",
        "Remplacer les joints du vérin",
        "Mesurer la pression",
        "Sectionneur Q1",
        "Gants de protection",
        "Presse 400 t",
    ):
        assert text in html, text
    assert "Intervenant" in html and "Responsable" in html
    assert "data:image/png;base64" not in html


def test_a_signed_work_order_shows_the_signature(prepared, manager_user, move):
    safety.complete_loto_step(prepared.loto_steps.get(), user=manager_user)
    wo = move(prepared, manager_user, S.APPROVED, S.IN_PROGRESS)
    safety.save_loto_step(
        LotoStep(work_order=wo, phase="UNLOCK", isolation_point="Sectionneur Q1"), user=manager_user
    )
    safety.complete_loto_step(wo.loto_steps.get(phase="UNLOCK"), user=manager_user)
    wo = move(wo, manager_user, S.COMPLETED)
    wo, _ = closure.save_closure(
        wo,
        user=manager_user,
        expected_version=wo.version,
        completion_report="Réparé : joints changés, essai concluant. " * 40,
    )
    wo = closure.sign(wo, user=manager_user, name="Karim Trabelsi", image=PNG)
    html = pdf.work_order_html(wo)
    assert "data:image/png;base64" in html and "Karim Trabelsi" in html
    assert pdf.work_order_pdf(wo).startswith(b"%PDF")


def test_the_pdf_endpoint(api_client, prepared, manager_user, make_member, other_site):
    api_client.force_authenticate(manager_user)
    response = api_client.get(f"/api/v1/work-orders/{prepared.id}/pdf/")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert f'filename="{prepared.code}.pdf"' in response["Content-Disposition"]
    assert response.content.startswith(b"%PDF")
    api_client.force_authenticate(make_member("technician", other_site))
    assert api_client.get(f"/api/v1/work-orders/{prepared.id}/pdf/").status_code == 404
