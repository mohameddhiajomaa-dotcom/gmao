"""API des AMDEC (SPEC 12, lot 22.1, E77) : grille, AMDEC, lignes, conversion, export.

Portée : une AMDEC d'équipement suit le site de l'équipement ; une AMDEC générique (sans site)
se lit avec `view_fmea` sur au moins un site et ne s'écrit qu'avec un rôle valable sur tous les
sites."""

from uuid import UUID

from django.db.models import F, Q
from django.http import Http404, HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_field,
    extend_schema_view,
)
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assets.models import Asset, AssetClass
from apps.core.api.base import HistoryMixin, scope_queryset
from apps.core.rbac import has_perm_somewhere, has_site_perm, site_access
from apps.people.models import Employee
from apps.preventive.models import IntervalUnit, JobPlan
from apps.reliability.models import (
    ActionStatus,
    Fmea,
    FmeaLine,
    FmeaStatus,
    WeibullAnalysis,
    WeibullMethod,
)
from apps.reliability.services import conversion, fmeas
from apps.reliability.services import grid as grids
from apps.reliability.services.export import fmea_xlsx
from apps.work.models import FailureCode

VIEW = "reliability.view_fmea"
ADD = "reliability.add_fmea"
CHANGE = "reliability.change_fmea"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def readable(user):
    """AMDEC lisibles : équipements des sites lus, génériques dès qu'un site est lu."""
    access = site_access(user, VIEW)
    rows = Fmea.objects.filter(organisation_id=user.organisation_id)
    if access.all_sites:
        return rows
    if not access.site_ids:
        return rows.none()
    return rows.filter(Q(site_id__in=access.site_ids) | Q(site__isnull=True))


def _overdue(line, today) -> bool:
    return bool(
        line.action_due_on
        and line.action_due_on < today
        and line.action_status != ActionStatus.DONE
        and line.fmea.status != FmeaStatus.ARCHIVED
    )


# Grille


class ScaleLevelSerializer(serializers.Serializer):
    level = serializers.IntegerField(min_value=1)
    label = serializers.CharField(max_length=60)
    description = serializers.CharField(allow_blank=True, required=False, max_length=300)


class FmeaGridSerializer(serializers.Serializer):
    severity_scale = ScaleLevelSerializer(many=True)
    occurrence_scale = ScaleLevelSerializer(many=True)
    detection_scale = ScaleLevelSerializer(many=True)
    acceptable_threshold = serializers.IntegerField(min_value=2)
    critical_threshold = serializers.IntegerField(min_value=2)
    max_criticality = serializers.IntegerField(read_only=True)


def _grid_data(grid) -> dict:
    return {
        "severity_scale": grid.severity_scale,
        "occurrence_scale": grid.occurrence_scale,
        "detection_scale": grid.detection_scale,
        "acceptable_threshold": grid.acceptable_threshold,
        "critical_threshold": grid.critical_threshold,
        "max_criticality": grids.max_criticality(grid),
    }


class FmeaGridView(APIView):
    """Grille AMDEC de l'organisation : lecture (`view_fmeagrid`), écriture sur tous les sites."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=FmeaGridSerializer)
    def get(self, request):
        if not has_perm_somewhere(request.user, "reliability.view_fmeagrid"):
            raise PermissionDenied
        grid = grids.for_organisation(request.user.organisation)
        return Response(FmeaGridSerializer(_grid_data(grid)).data)

    @extend_schema(request=FmeaGridSerializer, responses=FmeaGridSerializer)
    def patch(self, request):
        if not site_access(request.user, "reliability.change_fmeagrid").all_sites:
            raise PermissionDenied
        payload = FmeaGridSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        grid = grids.save_grid(
            grids.for_organisation(request.user.organisation),
            user=request.user,
            severity_scale=data["severity_scale"],
            occurrence_scale=data["occurrence_scale"],
            detection_scale=data["detection_scale"],
            acceptable_threshold=data["acceptable_threshold"],
            critical_threshold=data["critical_threshold"],
        )
        return Response(FmeaGridSerializer(_grid_data(grid)).data)


# AMDEC


class FmeaLineSerializer(serializers.ModelSerializer):
    failure_code_label = serializers.SerializerMethodField()
    action_owner_name = serializers.SerializerMethodField()
    pm_plan_code = serializers.CharField(source="pm_plan.code", read_only=True, allow_null=True)
    band = serializers.SerializerMethodField()
    band_after = serializers.SerializerMethodField()
    is_overdue = serializers.SerializerMethodField()

    class Meta:
        model = FmeaLine
        fields = [
            "id",
            "sequence",
            "function",
            "failure_code",
            "failure_code_label",
            "failure_mode",
            "effect",
            "cause",
            "detection_means",
            "severity",
            "occurrence",
            "detection",
            "criticality",
            "band",
            "recommended_action",
            "action_owner",
            "action_owner_name",
            "action_due_on",
            "action_status",
            "is_overdue",
            "pm_plan",
            "pm_plan_code",
            "severity_after",
            "occurrence_after",
            "detection_after",
            "criticality_after",
            "band_after",
        ]
        read_only_fields = fields

    def _grid(self):
        return self.context["grid"]

    def get_failure_code_label(self, line) -> str | None:
        return (
            f"{line.failure_code.code} — {line.failure_code.label_fr}"
            if line.failure_code_id
            else None
        )

    def get_action_owner_name(self, line) -> str | None:
        return line.action_owner.full_name if line.action_owner_id else None

    def get_band(self, line) -> str:
        return grids.band(self._grid(), line.criticality)

    def get_band_after(self, line) -> str:
        return grids.band(self._grid(), line.criticality_after)

    def get_is_overdue(self, line) -> bool:
        return _overdue(line, self.context["today"])


class FmeaSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True, allow_null=True)
    asset_code = serializers.CharField(source="asset.code", read_only=True, allow_null=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True, allow_null=True)
    asset_node_type = serializers.CharField(
        source="asset.node_type", read_only=True, allow_null=True
    )
    asset_class_code = serializers.CharField(
        source="asset_class.code", read_only=True, allow_null=True
    )
    asset_class_name = serializers.CharField(
        source="asset_class.name", read_only=True, allow_null=True
    )
    validated_by_name = serializers.CharField(
        source="validated_by.full_name", read_only=True, allow_null=True
    )
    is_generic = serializers.SerializerMethodField()
    lines = serializers.SerializerMethodField()
    lines_count = serializers.SerializerMethodField()
    critical_count = serializers.SerializerMethodField()
    overdue_actions = serializers.SerializerMethodField()
    max_criticality = serializers.SerializerMethodField()
    can_edit_analysis = serializers.SerializerMethodField()
    can_edit_tracking = serializers.SerializerMethodField()

    class Meta:
        model = Fmea
        fields = [
            "id",
            "code",
            "title",
            "revision",
            "status",
            "site",
            "site_code",
            "asset",
            "asset_code",
            "asset_name",
            "asset_node_type",
            "asset_class",
            "asset_class_code",
            "asset_class_name",
            "is_generic",
            "analysed_on",
            "team",
            "notes",
            "validated_at",
            "validated_by_name",
            "lines_count",
            "critical_count",
            "overdue_actions",
            "max_criticality",
            "can_edit_analysis",
            "can_edit_tracking",
            "lines",
            "created_at",
        ]
        read_only_fields = [
            field for field in fields if field not in {"title", "team", "analysed_on", "notes"}
        ]

    def _lines(self, fmea) -> list:
        return list(fmea.lines.all())

    def get_is_generic(self, fmea) -> bool:
        return fmea.asset_id is None

    @extend_schema_field(FmeaLineSerializer(many=True))
    def get_lines(self, fmea) -> list[dict]:
        return FmeaLineSerializer(self._lines(fmea), many=True, context=self.context).data

    def get_lines_count(self, fmea) -> int:
        return len(self._lines(fmea))

    def get_critical_count(self, fmea) -> int:
        grid = self.context["grid"]
        return sum(
            1 for line in self._lines(fmea) if grids.band(grid, line.criticality) == "CRITICAL"
        )

    def get_overdue_actions(self, fmea) -> int:
        today = self.context["today"]
        return sum(1 for line in self._lines(fmea) if _overdue(line, today))

    def get_max_criticality(self, fmea) -> int | None:
        values = [line.criticality for line in self._lines(fmea) if line.criticality is not None]
        return max(values, default=None)

    def _writable(self, fmea) -> bool:
        return fmeas.can_write(self.context["request"].user, fmea)

    def get_can_edit_analysis(self, fmea) -> bool:
        return fmea.status == FmeaStatus.DRAFT and self._writable(fmea)

    def get_can_edit_tracking(self, fmea) -> bool:
        return fmea.status != FmeaStatus.ARCHIVED and self._writable(fmea)


class FmeaCreateSerializer(serializers.Serializer):
    asset = serializers.UUIDField(required=False, allow_null=True)
    asset_class = serializers.UUIDField(required=False, allow_null=True)
    title = serializers.CharField(max_length=200)
    team = serializers.CharField(required=False, allow_blank=True)
    analysed_on = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class FmeaLineInputSerializer(serializers.Serializer):
    function = serializers.CharField(required=False, allow_blank=True)
    failure_code = serializers.UUIDField(required=False, allow_null=True)
    failure_mode = serializers.CharField(required=False, allow_blank=True)
    effect = serializers.CharField(required=False, allow_blank=True)
    cause = serializers.CharField(required=False, allow_blank=True)
    detection_means = serializers.CharField(required=False, allow_blank=True)
    severity = serializers.IntegerField(required=False, allow_null=True)
    occurrence = serializers.IntegerField(required=False, allow_null=True)
    detection = serializers.IntegerField(required=False, allow_null=True)
    recommended_action = serializers.CharField(required=False, allow_blank=True)
    action_owner = serializers.UUIDField(required=False, allow_null=True)
    action_due_on = serializers.DateField(required=False, allow_null=True)
    action_status = serializers.ChoiceField(choices=ActionStatus.choices, required=False)
    severity_after = serializers.IntegerField(required=False, allow_null=True)
    occurrence_after = serializers.IntegerField(required=False, allow_null=True)
    detection_after = serializers.IntegerField(required=False, allow_null=True)


class FmeaConvertSerializer(serializers.Serializer):
    asset = serializers.UUIDField(required=False, allow_null=True)
    job_plan = serializers.UUIDField(required=False, allow_null=True)
    interval_value = serializers.IntegerField(min_value=1, default=6)
    # Texte validé (et non un choix) : ne pas renommer les énumérations d'unité du préventif.
    interval_unit = serializers.CharField(default="MONTH", max_length=5)
    anchor_date = serializers.DateField(required=False, allow_null=True)
    job_plan_code = serializers.CharField(required=False, allow_blank=True, max_length=30)
    plan_code = serializers.CharField(required=False, allow_blank=True, max_length=30)
    plan_name = serializers.CharField(required=False, allow_blank=True, max_length=200)

    def validate_interval_unit(self, value: str) -> str:
        if value not in IntervalUnit.values:
            raise serializers.ValidationError("Unité : DAY, WEEK, MONTH ou YEAR.")
        return value


class FmeaConvertResultSerializer(serializers.Serializer):
    pm_plan = serializers.UUIDField()
    pm_plan_code = serializers.CharField()
    job_plan = serializers.UUIDField()
    job_plan_code = serializers.CharField()


class FailureModeSerializer(serializers.Serializer):
    source = serializers.ChoiceField(choices=["OWN", "TYPE"])
    fmea = serializers.UUIDField()
    fmea_code = serializers.CharField()
    revision = serializers.IntegerField()
    line = serializers.UUIDField()
    function = serializers.CharField()
    failure_mode = serializers.CharField()
    failure_code = serializers.CharField(allow_null=True)
    effect = serializers.CharField()
    cause = serializers.CharField()
    criticality = serializers.IntegerField(allow_null=True)
    band = serializers.CharField()
    recommended_action = serializers.CharField()


LINE = OpenApiParameter("line_id", OpenApiTypes.UUID, OpenApiParameter.PATH)
FILTERS = [
    OpenApiParameter("asset", OpenApiTypes.UUID),
    OpenApiParameter("include_components", OpenApiTypes.BOOL),
    OpenApiParameter("asset_class", OpenApiTypes.UUID),
    OpenApiParameter("site", OpenApiTypes.UUID),
    OpenApiParameter("status", str, enum=FmeaStatus.values),
    OpenApiParameter("generic", OpenApiTypes.BOOL),
    OpenApiParameter("overdue_actions", OpenApiTypes.BOOL),
    OpenApiParameter("search", str),
]


def _flag(value) -> bool:
    return str(value).lower() in {"1", "true", "yes"}


class FmeaViewSet(
    HistoryMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = FmeaSerializer
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not has_perm_somewhere(request.user, VIEW):
            raise PermissionDenied

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if getattr(self, "swagger_fake_view", False) or not self.request.user.is_authenticated:
            return context
        context["grid"] = grids.for_organisation(self.request.user.organisation)
        context["today"] = timezone.localdate()
        return context

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Fmea.objects.none()
        rows = (
            readable(self.request.user)
            .select_related("site", "asset", "asset_class", "validated_by")
            .prefetch_related(
                "lines__failure_code", "lines__action_owner", "lines__pm_plan", "lines__fmea"
            )
        )
        if self.action != "list":
            return rows
        params = self.request.query_params
        if params.get("asset"):
            asset = Asset.objects.filter(pk=params["asset"]).first()
            if asset is None:
                return rows.none()
            if _flag(params.get("include_components")):
                rows = rows.filter(asset__path__startswith=asset.path)
            else:
                rows = rows.filter(asset=asset)
        if params.get("asset_class"):
            rows = rows.filter(asset_class_id=params["asset_class"])
        if params.get("site"):
            rows = rows.filter(site_id=params["site"])
        if params.get("status"):
            rows = rows.filter(status=params["status"])
        if params.get("generic") is not None and params.get("generic") != "":
            rows = rows.filter(asset__isnull=_flag(params["generic"]))
        if _flag(params.get("overdue_actions")):
            rows = (
                rows.filter(
                    lines__action_due_on__lt=timezone.localdate(),
                    status__in=[FmeaStatus.DRAFT, FmeaStatus.VALIDATED],
                )
                .exclude(lines__action_status=ActionStatus.DONE)
                .distinct()
            )
        search = (params.get("search") or "").strip()
        if search:
            rows = rows.filter(
                Q(code__icontains=search)
                | Q(title__icontains=search)
                | Q(asset__code__icontains=search)
                | Q(asset__name__icontains=search)
                | Q(asset_class__name__icontains=search)
            )
        return rows.order_by("code", "-revision")

    def _detail(self, fmea, status_code=200):
        fmea = self.get_queryset().get(pk=fmea.pk)
        return Response(self.get_serializer(fmea).data, status=status_code)

    def _writable(self, fmea, perm=CHANGE):
        if not fmeas.can_write(self.request.user, fmea, perm):
            raise PermissionDenied

    @extend_schema(parameters=FILTERS)
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=FmeaCreateSerializer, responses={201: FmeaSerializer})
    def create(self, request):
        payload = FmeaCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        organisation_id = request.user.organisation_id
        asset = asset_class = None
        if data.get("asset"):
            asset = Asset.objects.filter(
                pk=data["asset"], site__organisation_id=organisation_id
            ).first()
            if asset is None:
                raise serializers.ValidationError({"asset": ["Équipement inconnu."]})
            if not has_site_perm(request.user, ADD, asset.site_id):
                raise PermissionDenied
        elif data.get("asset_class"):
            asset_class = AssetClass.objects.filter(
                pk=data["asset_class"], organisation_id=organisation_id
            ).first()
            if asset_class is None:
                raise serializers.ValidationError({"asset_class": ["Type inconnu."]})
            if not site_access(request.user, ADD).all_sites:
                raise PermissionDenied
        elif not has_perm_somewhere(request.user, ADD):
            raise PermissionDenied
        fmea = fmeas.create(
            user=request.user,
            title=data["title"],
            asset=asset,
            asset_class=asset_class,
            team=data.get("team", ""),
            analysed_on=data.get("analysed_on"),
            notes=data.get("notes", ""),
        )
        return self._detail(fmea, status.HTTP_201_CREATED)

    @extend_schema(request=FmeaSerializer, responses=FmeaSerializer)
    def partial_update(self, request, pk=None):
        fmea = self.get_object()
        self._writable(fmea)
        payload = FmeaSerializer(
            fmea, data=request.data, partial=True, context=self.get_serializer_context()
        )
        payload.is_valid(raise_exception=True)
        fmeas.update(fmea, user=request.user, **payload.validated_data)
        return self._detail(fmea)

    @extend_schema(request=None, responses=FmeaSerializer)
    @action(detail=True, methods=["post"])
    def validate(self, request, pk=None):
        fmea = self.get_object()
        self._writable(fmea)
        return self._detail(fmeas.validate(fmea, user=request.user))

    @extend_schema(request=None, responses={201: FmeaSerializer})
    @action(detail=True, methods=["post"], url_path="new-revision")
    def new_revision(self, request, pk=None):
        fmea = self.get_object()
        self._writable(fmea, ADD)
        return self._detail(fmeas.new_revision(fmea, user=request.user), status.HTTP_201_CREATED)

    @extend_schema(responses={(200, XLSX): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"], pagination_class=None)
    def export(self, request, pk=None):
        fmea = self.get_object()
        response = HttpResponse(fmea_xlsx(fmea), content_type=XLSX)
        response["Content-Disposition"] = (
            f'attachment; filename="{fmea.code}-rev{fmea.revision}.xlsx"'
        )
        return response

    def _line_fields(self, data: dict) -> dict:
        organisation_id = self.request.user.organisation_id
        fields = dict(data)
        if "failure_code" in fields and fields["failure_code"] is not None:
            code = FailureCode.objects.filter(
                pk=fields["failure_code"], organisation_id=organisation_id
            ).first()
            if code is None:
                raise serializers.ValidationError({"failure_code": ["Code inconnu."]})
            fields["failure_code"] = code
        if "action_owner" in fields and fields["action_owner"] is not None:
            owner = Employee.objects.filter(
                pk=fields["action_owner"], organisation_id=organisation_id
            ).first()
            if owner is None:
                raise serializers.ValidationError({"action_owner": ["Personne inconnue."]})
            fields["action_owner"] = owner
        return fields

    def _line(self, fmea, line_id) -> FmeaLine:
        try:
            pk = UUID(str(line_id))
        except ValueError:
            raise Http404 from None
        line = fmea.lines.filter(pk=pk).first()
        if line is None:
            raise Http404
        return line

    @extend_schema(request=FmeaLineInputSerializer, responses={201: FmeaLineSerializer})
    @action(detail=True, methods=["post"], url_path="lines")
    def add_line(self, request, pk=None):
        fmea = self.get_object()
        self._writable(fmea)
        payload = FmeaLineInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        line = fmeas.save_line(fmea, user=request.user, **self._line_fields(payload.validated_data))
        return Response(
            FmeaLineSerializer(line, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(parameters=[LINE], request=FmeaLineInputSerializer, responses=FmeaLineSerializer)
    @action(detail=True, methods=["patch", "delete"], url_path=r"lines/(?P<line_id>[^/.]+)")
    def line(self, request, pk=None, line_id=None):
        fmea = self.get_object()
        self._writable(fmea)
        line = self._line(fmea, line_id)
        if request.method == "DELETE":
            fmeas.delete_line(line, user=request.user)
            return Response(status=status.HTTP_204_NO_CONTENT)
        payload = FmeaLineInputSerializer(data=request.data, partial=True)
        payload.is_valid(raise_exception=True)
        line = fmeas.save_line(
            fmea, user=request.user, line=line, **self._line_fields(payload.validated_data)
        )
        return Response(FmeaLineSerializer(line, context=self.get_serializer_context()).data)

    @extend_schema(
        parameters=[LINE],
        request=FmeaConvertSerializer,
        responses={201: FmeaConvertResultSerializer},
    )
    @action(detail=True, methods=["post"], url_path=r"lines/(?P<line_id>[^/.]+)/create-pm-plan")
    def create_pm_plan(self, request, pk=None, line_id=None):
        fmea = self.get_object()
        line = self._line(fmea, line_id)
        payload = FmeaConvertSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        organisation_id = request.user.organisation_id
        asset = job_plan = None
        if data.get("asset"):
            asset = Asset.objects.filter(
                pk=data["asset"], site__organisation_id=organisation_id
            ).first()
            if asset is None:
                raise serializers.ValidationError({"asset": ["Équipement inconnu."]})
        if data.get("job_plan"):
            job_plan = JobPlan.objects.filter(
                pk=data["job_plan"], organisation_id=organisation_id
            ).first()
            if job_plan is None:
                raise serializers.ValidationError({"job_plan": ["Gamme inconnue."]})
        plan = conversion.to_pm_plan(
            line,
            user=request.user,
            asset=asset,
            job_plan=job_plan,
            interval_value=data["interval_value"],
            interval_unit=data["interval_unit"],
            anchor_date=data.get("anchor_date"),
            job_plan_code=data.get("job_plan_code") or None,
            plan_code=data.get("plan_code") or None,
            plan_name=data.get("plan_name") or None,
        )
        return Response(
            FmeaConvertResultSerializer(
                {
                    "pm_plan": plan.pk,
                    "pm_plan_code": plan.code,
                    "job_plan": plan.job_plan_id,
                    "job_plan_code": plan.job_plan.code,
                }
            ).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        parameters=[OpenApiParameter("asset", OpenApiTypes.UUID, required=True)],
        responses=FailureModeSerializer(many=True),
    )
    @action(detail=False, methods=["get"], url_path="failure-modes", pagination_class=None)
    def failure_modes(self, request):
        """Modes de défaillance d'un composant (SPEC 3.2) : son AMDEC et celle de son type."""
        asset = (
            Asset.objects.filter(
                pk=request.query_params.get("asset"),
                site__organisation_id=request.user.organisation_id,
            ).first()
            if request.query_params.get("asset")
            else None
        )
        if asset is None or not has_site_perm(request.user, VIEW, asset.site_id):
            raise Http404
        return Response(FailureModeSerializer(fmeas.failure_modes(asset), many=True).data)


# Loi de Weibull (lot 29.2, E85 ; SPEC 12).

VIEW_WEIBULL = "reliability.view_weibullanalysis"
ADD_WEIBULL = "reliability.add_weibullanalysis"


class WeibullPointSerializer(serializers.Serializer):
    t = serializers.FloatField()
    f = serializers.FloatField()


class WeibullAnalysisSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    asset_code = serializers.CharField(source="asset.code", read_only=True, default=None)
    asset_name = serializers.CharField(source="asset.name", read_only=True, default=None)
    asset_class_name = serializers.CharField(
        source="asset_class.name", read_only=True, default=None
    )
    created_by_name = serializers.SerializerMethodField()
    few_failures = serializers.SerializerMethodField()
    points = serializers.SerializerMethodField()
    machines = serializers.SerializerMethodField()

    class Meta:
        model = WeibullAnalysis
        fields = [
            "id",
            "site",
            "site_code",
            "asset",
            "asset_code",
            "asset_name",
            "asset_class",
            "asset_class_name",
            "period_start",
            "period_end",
            "observed_from",
            "method",
            "failure_count",
            "suspension_count",
            "beta",
            "eta_hours",
            "r_squared",
            "target_reliability",
            "recommended_interval_hours",
            "interval_days",
            "interpretation",
            "mtbf_hours",
            "observed_mtbf_hours",
            "few_failures",
            "points",
            "machines",
            "created_by_name",
            "computed_at",
        ]
        read_only_fields = fields

    def get_created_by_name(self, analysis) -> str:
        user = analysis.created_by
        return (user.full_name or user.email) if user else ""

    def get_few_failures(self, analysis) -> bool:
        return bool((analysis.data or {}).get("few_failures"))

    @extend_schema_field(WeibullPointSerializer(many=True))
    def get_points(self, analysis):
        return (analysis.data or {}).get("points", [])

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_machines(self, analysis):
        return (analysis.data or {}).get("machines", [])


class WeibullInputSerializer(serializers.Serializer):
    asset = serializers.UUIDField(required=False, allow_null=True)
    asset_class = serializers.UUIDField(required=False, allow_null=True)
    site = serializers.UUIDField(required=False, allow_null=True)
    period_start = serializers.DateField(required=False, allow_null=True)
    period_end = serializers.DateField(required=False, allow_null=True)
    method = serializers.ChoiceField(choices=WeibullMethod.choices, default=WeibullMethod.MLE)
    target_reliability = serializers.FloatField(default=0.9)

    def validate(self, attrs):
        if bool(attrs.get("asset")) == bool(attrs.get("asset_class")):
            raise serializers.ValidationError(
                {"asset": [_("Choisis une machine ou un type de machine.")]}
            )
        if attrs.get("asset_class") and not attrs.get("site"):
            raise serializers.ValidationError(
                {"site": [_("Choisis le site des machines de ce type.")]}
            )
        return attrs


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter("asset", OpenApiTypes.UUID),
            OpenApiParameter("asset_class", OpenApiTypes.UUID),
            OpenApiParameter("site", OpenApiTypes.UUID),
            OpenApiParameter(
                "for_asset",
                OpenApiTypes.UUID,
                description=(
                    "Analyses de la machine (ou de la machine d'un composant), puis de son type "
                    "sur son site"
                ),
            ),
        ]
    ),
    create=extend_schema(
        request=WeibullInputSerializer, responses={201: WeibullAnalysisSerializer}
    ),
)
class WeibullAnalysisViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """`GET|POST /reliability/weibull/`, `GET /reliability/weibull/{id}/` : analyses de Weibull
    des sites lus ; le calcul enregistre une analyse (ni modification ni suppression)."""

    serializer_class = WeibullAnalysisSerializer
    permission_classes = [IsAuthenticated]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not has_perm_somewhere(request.user, VIEW_WEIBULL):
            raise PermissionDenied

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return WeibullAnalysis.objects.none()
        rows = scope_queryset(
            WeibullAnalysis.objects.select_related("site", "asset", "asset_class", "created_by"),
            self.request.user,
            VIEW_WEIBULL,
            organisation_lookup="organisation",
        )
        if self.action != "list":
            return rows
        params = self.request.query_params
        try:
            if params.get("for_asset"):
                from apps.work.selectors import machine_of

                asset = Asset.objects.filter(pk=UUID(params["for_asset"])).first()
                if asset is None:
                    return rows.none()
                machine = machine_of(asset)
                same = Q(asset=machine)
                if machine.asset_class_id:
                    same |= Q(asset_class_id=machine.asset_class_id, site_id=machine.site_id)
                rows = rows.filter(same).order_by(F("asset").asc(nulls_last=True), "-computed_at")
            for key in ("asset", "asset_class", "site"):
                if params.get(key):
                    rows = rows.filter(**{f"{key}_id": UUID(params[key])})
        except ValueError:
            return rows.none()
        return rows

    def create(self, request, *args, **kwargs):
        from apps.core.models import Site
        from apps.reliability.services import weibull

        payload = WeibullInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        organisation = request.user.organisation_id
        asset = asset_class = None
        if data.get("asset"):
            asset = Asset.objects.select_related("site").filter(pk=data["asset"]).first()
            if (
                asset is None
                or asset.site.organisation_id != organisation
                or not has_site_perm(request.user, VIEW_WEIBULL, asset.site_id)
            ):
                raise Http404
            site = asset.site
        else:
            asset_class = AssetClass.objects.filter(
                pk=data["asset_class"], organisation_id=organisation
            ).first()
            site = Site.objects.filter(pk=data["site"], organisation_id=organisation).first()
            if (
                asset_class is None
                or site is None
                or not has_site_perm(request.user, VIEW_WEIBULL, site.pk)
            ):
                raise Http404
        if not has_site_perm(request.user, ADD_WEIBULL, site.pk):
            raise PermissionDenied
        analysis = weibull.analyse(
            user=request.user,
            site=site,
            asset=asset,
            asset_class=asset_class,
            period_start=data.get("period_start"),
            period_end=data.get("period_end"),
            method=data["method"],
            target_reliability=data["target_reliability"],
        )
        return Response(WeibullAnalysisSerializer(analysis).data, status=status.HTTP_201_CREATED)
