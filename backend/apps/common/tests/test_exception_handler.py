from rest_framework.exceptions import NotFound, ValidationError

from apps.common.api.exceptions import exception_handler
from apps.common.exceptions import BusinessRuleError


def test_business_rule_error_becomes_a_400_with_its_code():
    response = exception_handler(
        BusinessRuleError("Clôture impossible.", code="wo_close", errors={"cause": ["Requise."]}),
        {},
    )
    assert response.status_code == 400
    assert response.data == {
        "type": "business_rule",
        "code": "wo_close",
        "detail": "Clôture impossible.",
        "errors": {"cause": ["Requise."]},
    }


def test_validation_error_lists_errors_by_field():
    response = exception_handler(ValidationError({"code": ["Obligatoire."]}), {})
    assert response.status_code == 400
    assert response.data["type"] == "validation_error"
    assert response.data["errors"] == {"code": ["Obligatoire."]}


def test_not_found_uses_the_standard_shape():
    response = exception_handler(NotFound(), {})
    assert response.status_code == 404
    assert response.data["type"] == "not_found"
    assert response.data["errors"] == {}
    assert response.data["detail"]
