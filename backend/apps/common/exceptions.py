from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException


class BusinessRuleError(Exception):
    """Règle métier non respectée ; renvoyée au client en 400 avec un code stable."""

    def __init__(self, message: str, *, code: str = "business_rule", errors: dict | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.errors = errors or {}


class StaleVersionError(APIException):
    """Verrou optimiste : la fiche a changé depuis sa lecture (409, code `stale_version`)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "stale_version"
    default_detail = _(
        "Cette fiche a été modifiée entre-temps par quelqu'un d'autre. "
        "Rechargez-la avant d'enregistrer."
    )
