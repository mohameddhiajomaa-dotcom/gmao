"""Photos prises sur l'application terrain (lot 26.1, E81) : envoyées après les saisies, une à
une, avec leur propre clé d'idempotence ; « Photo avant » et « Photo après » d'un OT, photo d'une
DI (créée hors-ligne avec son identifiant)."""

from django.utils.translation import gettext as _
from rest_framework.exceptions import PermissionDenied

from apps.core.models import DocumentKind
from apps.core.rbac import has_site_perm
from apps.core.services import documents
from apps.work.models import SyncOperation
from apps.work.selectors import visible_requests
from apps.work.services import mobile_sync

PHASES = {"BEFORE": DocumentKind.PHOTO_BEFORE, "AFTER": DocumentKind.PHOTO_AFTER}
CHANGE_REQUEST = "work.change_workrequest"


def _attach_to_work_order(user, target_id, phase, file) -> dict:
    work_order = mobile_sync._work_order(user, {"work_order": target_id})
    if not mobile_sync._can_close_out(user, work_order):
        raise PermissionDenied
    kind = PHASES.get(phase or "")
    if kind is None:
        raise mobile_sync.SyncOutcomeError(
            "REJECTED", "validation", _("Précisez « avant » ou « après ».")
        )
    label = _("Photo avant") if kind == DocumentKind.PHOTO_BEFORE else _("Photo après")
    document = documents.attach(
        target=work_order,
        upload=file,
        kind=kind,
        title=f"{label} — {work_order.code}",
        user=user,
    )
    return {"document": str(document.pk)}


def _attach_to_request(user, target_id, file) -> dict:
    request = visible_requests(user).filter(pk=mobile_sync._uuid(target_id)).first()
    if request is None:
        raise mobile_sync._not_found(_("Demande inconnue."))
    if request.requested_by_id != user.pk and not has_site_perm(
        user, CHANGE_REQUEST, request.site_id
    ):
        raise PermissionDenied
    document = documents.attach(
        target=request,
        upload=file,
        kind=DocumentKind.PHOTO,
        title=f"{_('Photo')} — {request.code}",
        user=user,
    )
    return {"document": str(document.pk)}


def upload_photo(user, *, key, target: str, target_id, phase, file, at=None) -> SyncOperation:
    """Rattache la photo une seule fois (clé) ; renvoie l'opération gardée."""

    def call() -> dict:
        if target == "work_order":
            return _attach_to_work_order(user, target_id, phase, file)
        if target == "work_request":
            return _attach_to_request(user, target_id, file)
        raise mobile_sync.SyncOutcomeError("REJECTED", "validation", _("Cible inconnue."))

    return mobile_sync.record(
        user, key=key, kind="photo.upload", entity=str(target_id), at=at, call=call
    )
