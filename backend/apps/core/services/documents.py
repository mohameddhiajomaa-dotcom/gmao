"""Pièces jointes : contrôle du fichier (taille, type réel) et rattachement à une cible."""

import filetype
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from apps.core import targets
from apps.core.models import Document

# Types détectés sur le contenu (signature binaire) → extension enregistrée.
BINARY_TYPES = {
    "application/pdf": "pdf",
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
}
# Fichiers texte : pas de signature, on vérifie l'extension et l'encodage.
TEXT_TYPES = {"txt": "text/plain", "csv": "text/csv"}


def validate_upload(upload) -> tuple[str, str]:
    """`(type MIME, extension)` du fichier, ou `ValidationError`."""
    if upload.size > settings.DOCUMENT_MAX_SIZE:
        raise ValidationError(
            _("Fichier trop volumineux (%(max)s octets au maximum).")
            % {"max": settings.DOCUMENT_MAX_SIZE}
        )
    head = upload.read(8192)
    upload.seek(0)
    kind = filetype.guess(head)
    if kind is not None and kind.mime in BINARY_TYPES:
        return kind.mime, BINARY_TYPES[kind.mime]
    extension = upload.name.rsplit(".", 1)[-1].lower() if "." in upload.name else ""
    if kind is None and extension in TEXT_TYPES:
        try:
            head.decode("utf-8")
        except UnicodeDecodeError:
            pass
        else:
            return TEXT_TYPES[extension], extension
    raise ValidationError(_("Type de fichier non autorisé."))


def attach(
    *,
    target,
    upload,
    kind: str,
    title: str,
    document_date=None,
    user,
    validated: tuple[str, str] | None = None,
) -> Document:
    """`validated` : `(type MIME, extension)` déjà contrôlés par l'appelant (ex. un SVG de plan
    d'usine ou une image produite par le serveur) ; sinon le fichier est contrôlé ici."""
    mime_type, extension = validated or validate_upload(upload)
    document = Document(
        organisation_id=targets.organisation_id_of(target),
        site_id=targets.site_id_of(target),
        content_type=targets.content_type_of(target),
        object_id=target.pk,
        kind=kind,
        title=title,
        original_name=upload.name[:255],
        mime_type=mime_type,
        size_bytes=upload.size,
        document_date=document_date,
        created_by=user,
        updated_by=user,
    )
    document._extension = extension
    document.file.save(upload.name, upload, save=False)
    document.save()
    return document


def documents_of(target):
    return Document.objects.filter(
        content_type=targets.content_type_of(target), object_id=target.pk
    ).select_related("created_by")
