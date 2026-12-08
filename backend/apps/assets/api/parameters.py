"""API du paramétrage machine (lot 18, E70 et E71) : produits, paramètres et leurs demandes de
modification (règle 4), recettes, relevés réels et import, programmes automates."""

from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.assets.models import (
    Asset,
    ControllerProgram,
    MachineParameter,
    ParameterChange,
    ParameterReading,
    Product,
    Recipe,
    RecipeValue,
)
from apps.assets.services import parameters as services
from apps.assets.services import readings
from apps.core.api.base import OrganisationScopedViewSet, SiteScopedViewSet, scope_queryset
from apps.core.models import Document
from apps.core.rbac import has_site_perm

VIEW = "assets.view_machineparameter"
CHANGE = "assets.change_machineparameter"
ADD = "assets.add_machineparameter"
REQUEST = "assets.request_parameterchange"
APPROVE = "assets.approve_parameterchange"
READ = "assets.add_parameterreading"
PROGRAMS = "assets.add_controllerprogram"


def _drf(error: DjangoValidationError) -> ValidationError:
    return ValidationError(error.message_dict if hasattr(error, "error_dict") else error.messages)


def _require(user, perm: str, asset) -> None:
    if not has_site_perm(user, perm, asset.site_id):
        raise PermissionDenied


def _asset_field(request):
    return scope_queryset(Asset.objects.all(), request.user, "assets.view_asset")


# Produits ---------------------------------------------------------------------------------


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "code", "name", "is_active"]
        read_only_fields = ["id"]


class ProductViewSet(OrganisationScopedViewSet):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    permission_map = {
        "list": "assets.view_product",
        "retrieve": "assets.view_product",
        "create": "assets.add_product",
        "update": "assets.change_product",
        "partial_update": "assets.change_product",
        "destroy": "assets.delete_product",
    }
    search_fields = ["code", "name"]
    filterset_fields = ["is_active"]
    ordering = ["code"]

    def perform_destroy(self, instance):
        instance.delete()


# Paramètres -------------------------------------------------------------------------------


class MachineParameterSerializer(serializers.ModelSerializer):
    unit_code = serializers.CharField(source="unit.code", read_only=True, allow_null=True)
    last_reading = serializers.SerializerMethodField()
    pending_changes = serializers.SerializerMethodField()

    class Meta:
        model = MachineParameter
        fields = [
            "id",
            "asset",
            "code",
            "name",
            "category",
            "unit",
            "unit_code",
            "nominal_value",
            "min_value",
            "max_value",
            "is_critical",
            "deviation_action",
            "rank",
            "version",
            "last_reading",
            "pending_changes",
        ]
        read_only_fields = ["id", "version", "unit_code", "last_reading", "pending_changes"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request is not None and getattr(request.user, "is_authenticated", False):
            fields["asset"].queryset = _asset_field(request)
        # Une valeur existante ne change que par une demande (règle 4).
        if isinstance(self.instance, MachineParameter):
            for name in ("asset", "nominal_value", "min_value", "max_value"):
                fields[name].read_only = True
        return fields

    def validate(self, attrs):
        if self.instance is None:
            try:
                services.check_tolerances(
                    attrs.get("nominal_value"), attrs.get("min_value"), attrs.get("max_value")
                )
            except DjangoValidationError as error:
                raise _drf(error) from None
        return attrs

    def get_last_reading(self, row) -> dict | None:
        reading = row.readings.order_by("-read_at").first()
        if reading is None:
            return None
        return {
            "value": str(reading.value),
            "read_at": reading.read_at.isoformat(),
            "status": reading.status,
        }

    def get_pending_changes(self, row) -> int:
        return row.changes.filter(status="PENDING_APPROVAL").count()


class ChangeRequestSerializer(serializers.Serializer):
    field = serializers.ChoiceField(choices=["NOMINAL", "MIN", "MAX"])
    new_value = serializers.DecimalField(max_digits=14, decimal_places=4, allow_null=True)
    reason = serializers.CharField()
    recipe = serializers.PrimaryKeyRelatedField(
        queryset=Recipe.objects.all(), required=False, allow_null=True
    )


class ParameterChangeSerializer(serializers.ModelSerializer):
    parameter_code = serializers.CharField(source="parameter.code", read_only=True)
    parameter_name = serializers.CharField(source="parameter.name", read_only=True)
    is_critical = serializers.BooleanField(source="parameter.is_critical", read_only=True)
    asset = serializers.UUIDField(source="parameter.asset_id", read_only=True)
    asset_code = serializers.CharField(source="parameter.asset.code", read_only=True)
    asset_name = serializers.CharField(source="parameter.asset.name", read_only=True)
    recipe_label = serializers.SerializerMethodField()
    requested_by_name = serializers.CharField(source="requested_by.full_name", read_only=True)
    decided_by_name = serializers.CharField(
        source="decided_by.full_name", read_only=True, allow_null=True
    )
    can_decide = serializers.SerializerMethodField()

    class Meta:
        model = ParameterChange
        fields = [
            "id",
            "parameter",
            "parameter_code",
            "parameter_name",
            "is_critical",
            "asset",
            "asset_code",
            "asset_name",
            "recipe",
            "recipe_label",
            "field",
            "old_value",
            "new_value",
            "reason",
            "work_order",
            "requested_by_name",
            "requested_at",
            "status",
            "decided_by_name",
            "decided_at",
            "decision_comment",
            "can_decide",
        ]
        read_only_fields = fields

    def get_recipe_label(self, row) -> str | None:
        if row.recipe_id is None:
            return None
        return f"{row.recipe.product.code} · rév. {row.recipe.revision}"

    def get_can_decide(self, row) -> bool:
        request = self.context.get("request")
        if request is None or row.status != "PENDING_APPROVAL":
            return False
        return row.requested_by_id != request.user.pk and has_site_perm(
            request.user, APPROVE, row.parameter.asset.site_id
        )


class ParameterReadingSerializer(serializers.ModelSerializer):
    product = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(), required=False, allow_null=True, write_only=True
    )
    recipe_label = serializers.SerializerMethodField()
    read_by_name = serializers.CharField(
        source="read_by.full_name", read_only=True, allow_null=True
    )
    work_request_code = serializers.CharField(
        source="work_request.code", read_only=True, allow_null=True
    )

    class Meta:
        model = ParameterReading
        fields = [
            "id",
            "value",
            "product",
            "recipe",
            "recipe_label",
            "reference_value",
            "min_value",
            "max_value",
            "read_at",
            "source",
            "status",
            "work_request",
            "work_request_code",
            "read_by_name",
        ]
        read_only_fields = [
            "id",
            "recipe",
            "recipe_label",
            "reference_value",
            "min_value",
            "max_value",
            "source",
            "status",
            "work_request",
            "work_request_code",
            "read_by_name",
        ]
        extra_kwargs = {"read_at": {"required": False}}

    def get_recipe_label(self, row) -> str | None:
        return (
            None
            if row.recipe_id is None
            else f"{row.recipe.product.code} · rév. {row.recipe.revision}"
        )


class ImportSerializer(serializers.Serializer):
    asset = serializers.UUIDField()
    file = serializers.FileField()


class ImportErrorSerializer(serializers.Serializer):
    line = serializers.IntegerField()
    message = serializers.CharField()


class ImportResultSerializer(serializers.Serializer):
    created = serializers.IntegerField()
    errors = ImportErrorSerializer(many=True)


class MachineParameterViewSet(SiteScopedViewSet):
    """Paramètres d'une machine ou d'un composant (`?asset=`) ; une valeur ne change que par
    `change-request` (règle 4)."""

    queryset = MachineParameter.objects.select_related("asset", "unit")
    serializer_class = MachineParameterSerializer
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": ADD,
        "update": CHANGE,
        "partial_update": CHANGE,
        "destroy": "assets.delete_machineparameter",
        "change_request": VIEW,
        "history": VIEW,
        "readings": VIEW,
        "import_readings": VIEW,
    }
    site_id_lookup = "asset__site_id"
    organisation_lookup = "asset__site__organisation"
    filterset_fields = ["asset", "category", "is_critical"]
    ordering = ["rank", "code"]

    def perform_create(self, serializer):
        _require(self.request.user, ADD, serializer.validated_data["asset"])
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def perform_destroy(self, instance):
        instance.delete()

    @extend_schema(request=ChangeRequestSerializer, responses={201: ParameterChangeSerializer})
    @action(detail=True, methods=["post"], url_path="change-request")
    def change_request(self, request, pk=None):
        parameter = self.get_object()
        _require(request.user, REQUEST, parameter.asset)
        payload = ChangeRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        try:
            change = services.request_change(
                parameter,
                field=data["field"],
                new_value=data["new_value"],
                reason=data["reason"],
                recipe=data.get("recipe"),
                user=request.user,
            )
        except DjangoValidationError as error:
            raise _drf(error) from None
        body = ParameterChangeSerializer(change, context={"request": request}).data
        return Response(body, status=status.HTTP_201_CREATED)

    @extend_schema(responses=ParameterChangeSerializer(many=True))
    @action(detail=True, methods=["get"], pagination_class=None)
    def history(self, request, pk=None):
        rows = (
            self.get_object()
            .changes.select_related(
                "parameter__asset", "recipe__product", "requested_by", "decided_by"
            )
            .order_by("-requested_at")[:200]
        )
        return Response(
            ParameterChangeSerializer(rows, many=True, context={"request": request}).data
        )

    @extend_schema(
        request=ParameterReadingSerializer,
        responses={200: ParameterReadingSerializer(many=True), 201: ParameterReadingSerializer},
    )
    @action(detail=True, methods=["get", "post"], pagination_class=None)
    def readings(self, request, pk=None):
        """GET : les 100 derniers relevés ; POST : nouveau relevé (immuable)."""
        parameter = self.get_object()
        if request.method == "POST":
            _require(request.user, READ, parameter.asset)
            payload = ParameterReadingSerializer(data=request.data)
            payload.is_valid(raise_exception=True)
            data = payload.validated_data
            product = data.get("product")
            if product is not None and product.organisation_id != request.user.organisation_id:
                raise ValidationError({"product": ["Produit inconnu."]})
            try:
                reading = readings.record_reading(
                    parameter,
                    data["value"],
                    user=request.user,
                    product=product,
                    read_at=data.get("read_at"),
                )
            except DjangoValidationError as error:
                raise _drf(error) from None
            return Response(
                ParameterReadingSerializer(reading).data, status=status.HTTP_201_CREATED
            )
        rows = parameter.readings.select_related(
            "recipe__product", "read_by", "work_request"
        ).order_by("-read_at")[:100]
        return Response(ParameterReadingSerializer(rows, many=True).data)

    @extend_schema(request=ImportSerializer, responses=ImportResultSerializer)
    @action(
        detail=False,
        methods=["post"],
        url_path="import-readings",
        parser_classes=[MultiPartParser, FormParser],
    )
    def import_readings(self, request):
        """CSV « code ; valeur ; date ; produit » pour une machine."""
        payload = ImportSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        asset = _asset_field(request).filter(pk=payload.validated_data["asset"]).first()
        if asset is None:
            raise ValidationError({"asset": ["Machine inconnue."]})
        _require(request.user, READ, asset)
        raw = payload.validated_data["file"].read()
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            content = raw.decode("latin-1")
        return Response(
            ImportResultSerializer(readings.import_readings(asset, content, user=request.user)).data
        )


class DecisionSerializer(serializers.Serializer):
    comment = serializers.CharField(required=False, allow_blank=True)


class ParameterChangeViewSet(SiteScopedViewSet):
    """Historique et demandes de modification (`?status=PENDING_APPROVAL`, `?asset=`)."""

    queryset = ParameterChange.objects.select_related(
        "parameter__asset", "recipe__product", "requested_by", "decided_by"
    )
    serializer_class = ParameterChangeSerializer
    http_method_names = ["get", "post", "head", "options"]
    permission_map = {
        "list": "assets.view_parameterchange",
        "retrieve": "assets.view_parameterchange",
        "approve": APPROVE,
        "reject": APPROVE,
    }
    site_id_lookup = "parameter__asset__site_id"
    organisation_lookup = "parameter__asset__site__organisation"
    filterset_fields = {"status": ["exact"], "parameter__asset": ["exact"]}
    ordering = ["-requested_at"]

    def create(self, request, *args, **kwargs):  # une demande passe par le paramètre
        raise PermissionDenied

    def _decide(self, request, approved: bool):
        payload = DecisionSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        comment = payload.validated_data.get("comment", "")
        decide = services.approve if approved else services.reject
        try:
            change = decide(self.get_object(), user=request.user, comment=comment)
        except DjangoValidationError as error:
            raise _drf(error) from None
        return Response(ParameterChangeSerializer(change, context={"request": request}).data)

    @extend_schema(request=DecisionSerializer, responses=ParameterChangeSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._decide(request, True)

    @extend_schema(request=DecisionSerializer, responses=ParameterChangeSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._decide(request, False)


# Recettes ---------------------------------------------------------------------------------


class RecipeValueSerializer(serializers.ModelSerializer):
    class Meta:
        model = RecipeValue
        fields = ["id", "parameter", "nominal_value", "min_value", "max_value"]
        read_only_fields = ["id"]


class RecipeSerializer(serializers.ModelSerializer):
    product_code = serializers.CharField(source="product.code", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    values = RecipeValueSerializer(many=True, read_only=True)
    approved_by_name = serializers.CharField(
        source="approved_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = Recipe
        fields = [
            "id",
            "asset",
            "product",
            "product_code",
            "product_name",
            "revision",
            "status",
            "approved_by_name",
            "approved_at",
            "values",
        ]
        read_only_fields = [
            "id",
            "revision",
            "status",
            "approved_by_name",
            "approved_at",
            "values",
            "product_code",
            "product_name",
        ]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request is not None and getattr(request.user, "is_authenticated", False):
            fields["asset"].queryset = _asset_field(request)
            fields["product"].queryset = Product.objects.filter(
                organisation_id=request.user.organisation_id
            )
        return fields


class RecipeValuesInputSerializer(serializers.Serializer):
    values = RecipeValueSerializer(many=True)


class ActivateSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True)


class RecipeViewSet(SiteScopedViewSet):
    """Recettes d'une machine (`?asset=`) : brouillon modifiable, activation historisée."""

    queryset = Recipe.objects.select_related("asset", "product", "approved_by").prefetch_related(
        "values"
    )
    serializer_class = RecipeSerializer
    http_method_names = ["get", "post", "put", "head", "options"]
    permission_map = {
        "list": "assets.view_recipe",
        "retrieve": "assets.view_recipe",
        "create": "assets.add_recipe",
        "set_values": "assets.change_recipe",
        "activate": "assets.change_recipe",
    }
    site_id_lookup = "asset__site_id"
    organisation_lookup = "asset__site__organisation"
    filterset_fields = ["asset", "product", "status"]
    ordering = ["product__code", "-revision"]

    def update(self, request, *args, **kwargs):
        raise PermissionDenied

    def perform_create(self, serializer):
        data = serializer.validated_data
        _require(self.request.user, "assets.add_recipe", data["asset"])
        try:
            serializer.instance = services.create_recipe(
                data["asset"], data["product"], user=self.request.user
            )
        except DjangoValidationError as error:
            raise _drf(error) from None

    @extend_schema(request=RecipeValuesInputSerializer, responses=RecipeSerializer)
    @action(detail=True, methods=["put"], url_path="values")
    def set_values(self, request, pk=None):
        recipe = self.get_object()
        payload = RecipeValuesInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            for row in payload.validated_data["values"]:
                services.set_recipe_value(
                    recipe,
                    row["parameter"],
                    nominal=row["nominal_value"],
                    minimum=row.get("min_value"),
                    maximum=row.get("max_value"),
                )
        except DjangoValidationError as error:
            raise _drf(error) from None
        recipe.refresh_from_db()
        return Response(RecipeSerializer(recipe, context={"request": request}).data)

    @extend_schema(request=ActivateSerializer, responses=RecipeSerializer)
    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        payload = ActivateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            recipe = services.activate_recipe(
                self.get_object(),
                user=request.user,
                reason=payload.validated_data.get("reason", ""),
            )
        except DjangoValidationError as error:
            raise _drf(error) from None
        return Response(RecipeSerializer(recipe, context={"request": request}).data)


# Programmes automates ---------------------------------------------------------------------


class ControllerProgramSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.full_name", read_only=True, allow_null=True)
    work_order_code = serializers.CharField(
        source="work_order.code", read_only=True, allow_null=True
    )
    backup_name = serializers.CharField(
        source="backup_document.original_name", read_only=True, allow_null=True
    )

    class Meta:
        model = ControllerProgram
        fields = [
            "id",
            "asset",
            "program_type",
            "device",
            "version_label",
            "backup_document",
            "backup_name",
            "checksum_sha256",
            "backed_up_at",
            "author_name",
            "change_note",
            "work_order",
            "work_order_code",
            "is_current",
        ]
        read_only_fields = ["id", "checksum_sha256", "author_name", "is_current", "backup_name"]
        extra_kwargs = {"backed_up_at": {"required": False}}

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request is not None and getattr(request.user, "is_authenticated", False):
            fields["asset"].queryset = _asset_field(request)
            fields["backup_document"].queryset = Document.objects.filter(
                organisation_id=request.user.organisation_id
            )
        return fields


class ControllerProgramViewSet(SiteScopedViewSet):
    """Programmes automates, IHM, robots, firmwares d'une machine (`?asset=`)."""

    queryset = ControllerProgram.objects.select_related(
        "asset", "author", "work_order", "backup_document"
    )
    serializer_class = ControllerProgramSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_map = {
        "list": "assets.view_controllerprogram",
        "retrieve": "assets.view_controllerprogram",
        "create": PROGRAMS,
        "partial_update": "assets.change_controllerprogram",
    }
    site_id_lookup = "asset__site_id"
    organisation_lookup = "asset__site__organisation"
    filterset_fields = ["asset", "program_type", "is_current"]
    ordering = ["program_type", "device", "-backed_up_at"]

    def perform_create(self, serializer):
        _require(self.request.user, PROGRAMS, serializer.validated_data["asset"])
        try:
            serializer.instance = readings.save_program(
                ControllerProgram(**serializer.validated_data), user=self.request.user
            )
        except DjangoValidationError as error:
            raise _drf(error) from None

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)
