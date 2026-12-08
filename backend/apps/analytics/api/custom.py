"""API des widgets sur mesure (bloc 4.1, E67)."""

from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.analytics import custom
from apps.analytics.models import CustomWidget
from apps.analytics.services.dashboard import custom_widgets


def _drf(error: DjangoValidationError) -> ValidationError:
    return ValidationError(error.message_dict if hasattr(error, "error_dict") else error.messages)


class CustomWidgetSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source="owner.full_name", read_only=True)
    is_owner = serializers.SerializerMethodField()
    where = serializers.JSONField(required=False)

    class Meta:
        model = CustomWidget
        fields = [
            "id",
            "name",
            "resource",
            "where",
            "display",
            "group_by",
            "date_field",
            "months",
            "measure",
            "measure_field",
            "is_shared",
            "on_home",
            "on_indicators",
            "owner_name",
            "is_owner",
        ]
        read_only_fields = ["id", "owner_name", "is_owner"]

    def get_is_owner(self, row) -> bool:
        request = self.context.get("request")
        return bool(request and row.owner_id == request.user.pk)

    def validate(self, attrs):
        merged = {
            field: getattr(self.instance, field)
            for field in self.Meta.fields
            if self.instance is not None and hasattr(self.instance, field)
        }
        merged.update(attrs)
        try:
            clean = custom.validate(merged, self.context["request"].user)
        except DjangoValidationError as error:
            raise _drf(error) from None
        attrs["where"] = clean["where"]
        return attrs


class CustomWidgetValueSerializer(serializers.Serializer):
    key = serializers.CharField(allow_blank=True)
    label = serializers.CharField()
    value = serializers.FloatField()


class CustomWidgetPointSerializer(serializers.Serializer):
    month = serializers.DateField()
    value = serializers.FloatField()


class CustomWidgetItemSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    label = serializers.CharField()
    link = serializers.ChoiceField(choices=["work_order", "request", "asset", "item", "pm_plan"])


class CustomWidgetDataSerializer(serializers.Serializer):
    total = serializers.FloatField()
    values = CustomWidgetValueSerializer(many=True)
    series = CustomWidgetPointSerializer(many=True)
    items = CustomWidgetItemSerializer(many=True)


class CustomWidgetViewSet(viewsets.ModelViewSet):
    """Les widgets de l'utilisateur et ceux partagés dans l'organisation ; seul l'auteur les
    modifie. Les données se calculent avec les droits de celui qui regarde."""

    serializer_class = CustomWidgetSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return CustomWidget.objects.none()
        return custom_widgets(self.request.user).select_related("owner")

    def perform_create(self, serializer):
        if self.request.user.organisation_id is None:
            raise PermissionDenied
        serializer.save(organisation_id=self.request.user.organisation_id, owner=self.request.user)

    def _own(self, row):
        if row.owner_id != self.request.user.pk:
            raise PermissionDenied

    def perform_update(self, serializer):
        self._own(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._own(instance)
        instance.delete()

    def _data(self, row) -> Response:
        try:
            body = custom.compute(row, self.request.user)
        except DjangoValidationError as error:
            raise _drf(error) from None
        return Response(CustomWidgetDataSerializer(body).data)

    @extend_schema(responses=CustomWidgetDataSerializer)
    @action(detail=True, methods=["get"])
    def data(self, request, pk=None):
        return self._data(self.get_object())

    @extend_schema(request=CustomWidgetSerializer, responses=CustomWidgetDataSerializer)
    @action(detail=False, methods=["post"])
    def preview(self, request):
        """Données d'une définition, sans l'enregistrer (aperçu de l'éditeur)."""
        payload = CustomWidgetSerializer(data=request.data, context={"request": request})
        payload.is_valid(raise_exception=True)
        row = CustomWidget(
            organisation_id=request.user.organisation_id,
            owner=request.user,
            **payload.validated_data,
        )
        return self._data(row)
