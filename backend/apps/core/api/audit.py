import django_filters
from django.utils.translation import gettext_lazy as _
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from apps.core.api.audit_serializers import AuditLogEntrySerializer
from apps.core.api.base import HasSitePermission
from apps.core.models import AuditLogEntry


class AuditLogFilter(django_filters.FilterSet):
    target = django_filters.CharFilter(method="filter_target", label=_("objet (app.modèle:id)"))
    actor = django_filters.UUIDFilter(field_name="actor_id")
    action = django_filters.ChoiceFilter(choices=AuditLogEntry._meta.get_field("action").choices)
    date_from = django_filters.DateFilter(field_name="timestamp", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="timestamp", lookup_expr="date__lte")

    class Meta:
        model = AuditLogEntry
        fields = ["target", "actor", "action", "date_from", "date_to"]

    def filter_target(self, queryset, name, value):
        label, _sep, pk = value.partition(":")
        app_label, _dot, model = label.partition(".")
        if not (app_label and model and pk):
            return queryset.none()
        return queryset.filter(
            content_type__app_label=app_label, content_type__model=model, object_pk=pk
        )


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Journal d'audit de l'organisation de l'utilisateur."""

    serializer_class = AuditLogEntrySerializer
    permission_classes = [IsAuthenticated, HasSitePermission]
    filterset_class = AuditLogFilter
    search_fields = ["object_repr"]
    ordering_fields = ["timestamp"]
    ordering = ["-timestamp", "-id"]

    def get_required_permission(self) -> str:
        return "core.view_auditlogentry"

    def get_queryset(self):
        qs = AuditLogEntry.objects.select_related("actor", "content_type")
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        user = self.request.user
        if user.is_superuser and user.organisation_id is None:
            return qs
        return qs.filter(organisation_id=user.organisation_id)
