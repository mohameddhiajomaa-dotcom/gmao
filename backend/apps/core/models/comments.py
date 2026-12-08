from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel

from .organisation import Organisation, Site


class Comment(BaseModel, SoftDeleteModel):
    """Commentaire attaché à un objet (cible), visible de qui peut lire l'objet."""

    organisation = models.ForeignKey(
        Organisation, verbose_name=_("organisation"), on_delete=models.PROTECT, related_name="+"
    )
    site = models.ForeignKey(
        Site,
        verbose_name=_("site"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    content_type = models.ForeignKey(
        "contenttypes.ContentType", verbose_name=_("type d'objet"), on_delete=models.PROTECT
    )
    object_id = models.UUIDField(_("objet"))
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("auteur"),
        on_delete=models.PROTECT,
        related_name="comments",
    )
    body = models.TextField(_("commentaire"), max_length=5000)

    class Meta:
        verbose_name = _("commentaire")
        verbose_name_plural = _("commentaires")
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["content_type", "object_id"], name="core_comment_target_idx")
        ]

    def __str__(self) -> str:
        return self.body[:60]
