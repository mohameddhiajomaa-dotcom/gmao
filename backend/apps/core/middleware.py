from apps.core.services.audit import current_request


class AuditContextMiddleware:
    """Rend la requête en cours visible du journal d'audit.

    L'auteur est lu au moment de l'enregistrement : DRF recopie l'utilisateur authentifié
    par JWT sur la requête Django, après le passage de ce middleware.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = current_request.set(request)
        try:
            return self.get_response(request)
        finally:
            current_request.reset(token)
