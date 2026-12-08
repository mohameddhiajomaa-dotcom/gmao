"""Authentification par clé d'API (lot 24.3, E79).

Branchée **seulement** sur les vues d'intégration (jamais dans `DEFAULT_AUTHENTICATION_CLASSES`) :
une clé n'ouvre aucune autre route. En-tête : `Authorization: Api-Key gmao_…`."""

from django.utils.translation import gettext_lazy as _
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from apps.core.models import IntegrationClient
from apps.core.services import integrations

KEYWORD = "Api-Key"


class IntegrationPrincipal:
    """« Utilisateur » d'une requête authentifiée par clé : l'organisation vient de la clé."""

    is_authenticated = True
    is_active = True
    is_superuser = False
    is_anonymous = False

    def __init__(self, client: IntegrationClient):
        self.client = client
        # Identifiant propre à la clé : sert au compteur de débit (`ScopedRateThrottle`).
        self.pk = f"api-{client.key_prefix}"
        self.organisation_id = client.organisation_id

    def __str__(self) -> str:
        return f"api:{self.client.key_prefix}"


class IntegrationKeyAuthentication(BaseAuthentication):
    def authenticate(self, request):
        header = request.META.get("HTTP_AUTHORIZATION", "")
        if not header.startswith(f"{KEYWORD} "):
            return None
        client = integrations.authenticate(header[len(KEYWORD) + 1 :])
        if client is None:
            raise AuthenticationFailed(_("Clé d'API invalide ou révoquée."))
        return IntegrationPrincipal(client), client

    def authenticate_header(self, request) -> str:
        return KEYWORD


class HasIntegrationScope(BasePermission):
    """La clé doit porter la portée `required_scope` de la vue."""

    message = _("Cette clé d'API n'a pas la portée nécessaire.")

    def has_permission(self, request, view) -> bool:
        client = request.auth
        return isinstance(client, IntegrationClient) and view.required_scope in client.scopes


try:  # Documentation OpenAPI du schéma d'authentification par clé.
    from drf_spectacular.extensions import OpenApiAuthenticationExtension

    class IntegrationKeyScheme(OpenApiAuthenticationExtension):
        target_class = "apps.core.integration_auth.IntegrationKeyAuthentication"
        name = "ApiKeyAuth"

        def get_security_definition(self, auto_schema):
            return {
                "type": "apiKey",
                "in": "header",
                "name": "Authorization",
                "description": "Api-Key gmao_…",
            }
except ImportError:  # pragma: no cover
    pass
