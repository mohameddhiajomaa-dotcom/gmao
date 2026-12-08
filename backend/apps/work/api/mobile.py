"""API de l'application terrain (lot 26.1, E81 ; conception 03 § 20).

- `GET /mobile/bootstrap/` : instantané complet du technicien ;
- `POST /mobile/sync/` : lot de saisies idempotentes (50 au plus) → un résultat par saisie ;
- `POST /mobile/photos/` : une photo (multipart) avec sa clé, envoyée après les saisies."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.work.models import SyncOperation
from apps.work.services import mobile_bootstrap, mobile_photos, mobile_sync

QUANTITY = {"max_digits": 14, "decimal_places": 3}
MEASURE = {"max_digits": 16, "decimal_places": 4}


# --- Instantané ------------------------------------------------------------------------------


class MobileProfileSerializer(serializers.Serializer):
    user_id = serializers.UUIDField()
    full_name = serializers.CharField()
    employee_id = serializers.UUIDField(allow_null=True)
    site_ids = serializers.ListField(child=serializers.UUIDField())


class MobileAssetRefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    asset_class_id = serializers.UUIDField(allow_null=True)


class MobileLotoStepSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    phase = serializers.CharField()
    sequence = serializers.IntegerField()
    isolation_point = serializers.CharField()
    instruction = serializers.CharField(allow_blank=True)
    done_at = serializers.DateTimeField(allow_null=True)


class MobileTaskSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    sequence = serializers.IntegerField()
    description = serializers.CharField()
    result_type = serializers.CharField()
    unit = serializers.CharField(allow_blank=True)
    expected_min = serializers.DecimalField(allow_null=True, **MEASURE)
    expected_max = serializers.DecimalField(allow_null=True, **MEASURE)
    result = serializers.CharField(allow_blank=True)
    measured_value = serializers.DecimalField(allow_null=True, **MEASURE)
    comment = serializers.CharField(allow_blank=True)
    done_at = serializers.DateTimeField(allow_null=True)


class MobilePartSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    item_id = serializers.UUIDField(allow_null=True)
    item_code = serializers.CharField(allow_blank=True)
    item_name = serializers.CharField(allow_blank=True)
    unit = serializers.CharField(allow_blank=True)
    stocked = serializers.BooleanField()
    serialized = serializers.BooleanField()
    warehouse_id = serializers.UUIDField(allow_null=True)
    quantity_planned = serializers.DecimalField(**QUANTITY)
    quantity_used = serializers.DecimalField(**QUANTITY)
    available = serializers.DecimalField(allow_null=True, **QUANTITY)


class MobileClosureSerializer(serializers.Serializer):
    failure_class = serializers.UUIDField(allow_null=True)
    failure_problem = serializers.UUIDField(allow_null=True)
    failure_cause = serializers.UUIDField(allow_null=True)
    failure_remedy = serializers.UUIDField(allow_null=True)
    failure_to_classify = serializers.BooleanField()
    failure_observed = serializers.CharField(allow_blank=True)
    completion_report = serializers.CharField(allow_blank=True)
    signed_at = serializers.DateTimeField(allow_null=True)
    signed_by_name = serializers.CharField(allow_blank=True)


class MobileWorkOrderSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    title = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    priority = serializers.IntegerField()
    work_type = serializers.CharField(allow_blank=True)
    base_state = serializers.CharField()
    status_label = serializers.CharField(allow_blank=True)
    site_id = serializers.UUIDField()
    asset = MobileAssetRefSerializer(allow_null=True)
    place = serializers.CharField(allow_blank=True)
    planned_start = serializers.DateTimeField(allow_null=True)
    planned_end = serializers.DateTimeField(allow_null=True)
    due_date = serializers.DateTimeField(allow_null=True)
    actual_start = serializers.DateTimeField(allow_null=True)
    actual_end = serializers.DateTimeField(allow_null=True)
    production_stopped = serializers.BooleanField()
    requires_loto = serializers.BooleanField()
    requires_permit = serializers.BooleanField()
    permit_ok = serializers.BooleanField()
    can_execute = serializers.BooleanField()
    can_start = serializers.BooleanField()
    can_complete = serializers.BooleanField()
    my_timer_started_at = serializers.DateTimeField(allow_null=True)
    is_corrective = serializers.BooleanField()
    loto_steps = MobileLotoStepSerializer(many=True)
    tasks = MobileTaskSerializer(many=True)
    parts = MobilePartSerializer(many=True)
    closure = MobileClosureSerializer()


class MobileMachineSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    site_id = serializers.UUIDField()
    asset_class_id = serializers.UUIDField(allow_null=True)
    place = serializers.CharField(allow_blank=True)


class MobileWarehouseStockSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    site_id = serializers.UUIDField()
    available = serializers.DecimalField(**QUANTITY)


class MobileItemSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    unit = serializers.CharField(allow_blank=True)
    serialized = serializers.BooleanField()
    warehouses = MobileWarehouseStockSerializer(many=True)


class MobileFailureCodeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    level = serializers.CharField()
    code = serializers.CharField()
    label = serializers.CharField()
    parent_id = serializers.UUIDField(allow_null=True)
    asset_class_ids = serializers.ListField(child=serializers.UUIDField())


class MobileSymptomSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    label = serializers.CharField()


class MobileBootstrapSerializer(serializers.Serializer):
    generated_at = serializers.DateTimeField()
    profile = MobileProfileSerializer()
    work_orders = MobileWorkOrderSerializer(many=True)
    machines = MobileMachineSerializer(many=True)
    items = MobileItemSerializer(many=True)
    failure_codes = MobileFailureCodeSerializer(many=True)
    symptoms = MobileSymptomSerializer(many=True)


# --- Synchronisation -------------------------------------------------------------------------


class MobileOperationSerializer(serializers.Serializer):
    key = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=[(kind, kind) for kind in mobile_sync.KINDS])
    at = serializers.DateTimeField()
    payload = serializers.JSONField(required=False, default=dict)

    def validate_payload(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Objet attendu.")
        return value


class MobileSyncRequestSerializer(serializers.Serializer):
    operations = serializers.ListField(
        child=MobileOperationSerializer(), min_length=1, max_length=mobile_sync.MAX_BATCH
    )


SYNC_STATUSES = [(value, value) for value in ("APPLIED", "CONFLICT", "REJECTED", "HELD")]


class MobileSyncResultSerializer(serializers.Serializer):
    key = serializers.UUIDField()
    status = serializers.ChoiceField(choices=SYNC_STATUSES)
    entity = serializers.UUIDField(allow_null=True)
    code = serializers.CharField(allow_blank=True)
    message = serializers.CharField(allow_blank=True)
    errors = serializers.DictField(child=serializers.ListField(child=serializers.CharField()))
    detail = serializers.JSONField()
    result = serializers.JSONField()


class MobileSyncResponseSerializer(serializers.Serializer):
    results = MobileSyncResultSerializer(many=True)


class MobilePhotoSerializer(serializers.Serializer):
    key = serializers.UUIDField()
    target = serializers.ChoiceField(choices=[("work_order", "OT"), ("work_request", "DI")])
    target_id = serializers.UUIDField()
    phase = serializers.ChoiceField(
        choices=[("BEFORE", "Avant"), ("AFTER", "Après")], required=False, allow_blank=True
    )
    at = serializers.DateTimeField(required=False, allow_null=True)
    file = serializers.FileField()


class MobilePhotoResultSerializer(serializers.Serializer):
    key = serializers.UUIDField()
    status = serializers.ChoiceField(choices=SYNC_STATUSES[:3])
    code = serializers.CharField(allow_blank=True)
    message = serializers.CharField(allow_blank=True)
    errors = serializers.DictField(child=serializers.ListField(child=serializers.CharField()))
    document = serializers.UUIDField(allow_null=True)


class MobileBootstrapView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=MobileBootstrapSerializer)
    def get(self, request):
        return Response(MobileBootstrapSerializer(mobile_bootstrap.snapshot(request.user)).data)


class MobileSyncView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=MobileSyncRequestSerializer, responses=MobileSyncResponseSerializer)
    def post(self, request):
        payload = MobileSyncRequestSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        results = mobile_sync.apply_batch(request.user, payload.validated_data["operations"])
        return Response(MobileSyncResponseSerializer({"results": results}).data)


class MobilePhotoView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        request={"multipart/form-data": MobilePhotoSerializer},
        responses={
            200: MobilePhotoResultSerializer,
            201: MobilePhotoResultSerializer,
            400: MobilePhotoResultSerializer,
        },
    )
    def post(self, request):
        payload = MobilePhotoSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        known = SyncOperation.objects.filter(user=request.user, key=data["key"]).exists()
        row = mobile_photos.upload_photo(
            request.user,
            key=data["key"],
            target=data["target"],
            target_id=data["target_id"],
            phase=data.get("phase") or None,
            file=data["file"],
            at=data.get("at"),
        )
        body = MobilePhotoResultSerializer(
            {
                "key": row.key,
                "status": row.status,
                "code": row.code,
                "message": row.message,
                "errors": row.errors,
                "document": (row.result or {}).get("document"),
            }
        ).data
        if row.status != "APPLIED":
            return Response(body, status=status.HTTP_400_BAD_REQUEST)
        return Response(body, status=status.HTTP_200_OK if known else status.HTTP_201_CREATED)
