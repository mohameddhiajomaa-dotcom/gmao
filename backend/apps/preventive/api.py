"""API des gammes et des plans préventifs (lot 16.1)."""

from datetime import date

from django.http import Http404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assets.api.templates import TemplateNodeViewSet
from apps.assets.models import Asset, AssetClass, Meter
from apps.core.api.base import OrganisationScopedViewSet, SiteScopedViewSet
from apps.core.models import LookupValue, UnitOfMeasure
from apps.core.rbac import has_site_perm
from apps.inventory.models import Item
from apps.locations.models import Location
from apps.monitoring.models import MeasurementPoint
from apps.people.models import Skill, Team, Trade
from apps.preventive.models import (
    InspectionRoute,
    JobPlan,
    JobPlanStatus,
    PMPlan,
    PMPlanStatus,
    TemplatePmPlan,
)
from apps.preventive.services import forecast, generation, job_plans, plans, routes
from apps.preventive.services import templates as pm_templates
from apps.preventive.services.schedule import add_months


def _org(serializer) -> str | None:
    request = serializer.context.get("request")
    return getattr(getattr(request, "user", None), "organisation_id", None)


class JobPlanTaskSerializer(serializers.Serializer):
    description = serializers.CharField()
    duration_hours = serializers.DecimalField(max_digits=6, decimal_places=2, required=False)
    trade = serializers.PrimaryKeyRelatedField(
        queryset=Trade.objects.all(), required=False, allow_null=True
    )
    trade_name = serializers.CharField(source="trade.name", read_only=True, allow_null=True)
    headcount = serializers.IntegerField(min_value=1, required=False)
    result_type = serializers.ChoiceField(choices=["CHECK", "MEASURE", "TEXT"], required=False)
    unit = serializers.PrimaryKeyRelatedField(
        queryset=UnitOfMeasure.objects.all(), required=False, allow_null=True
    )
    expected_min = serializers.DecimalField(
        max_digits=12, decimal_places=3, required=False, allow_null=True
    )
    expected_max = serializers.DecimalField(
        max_digits=12, decimal_places=3, required=False, allow_null=True
    )
    tool = serializers.PrimaryKeyRelatedField(
        queryset=LookupValue.objects.filter(domain="tool"), required=False, allow_null=True
    )
    tool_label = serializers.CharField(source="tool.label_fr", read_only=True, allow_null=True)
    priority = serializers.IntegerField(min_value=1, max_value=4, required=False, allow_null=True)


class JobPlanKitSerializer(serializers.Serializer):
    item = serializers.PrimaryKeyRelatedField(queryset=Item.objects.all())
    item_code = serializers.CharField(source="item.code", read_only=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)


class JobPlanSkillSerializer(serializers.Serializer):
    skill = serializers.PrimaryKeyRelatedField(queryset=Skill.objects.all())
    skill_name = serializers.CharField(source="skill.name", read_only=True)
    min_level = serializers.IntegerField(min_value=1, max_value=4)


class JobPlanSerializer(serializers.ModelSerializer):
    tasks = JobPlanTaskSerializer(many=True, required=False)
    parts = JobPlanKitSerializer(many=True, required=False)
    skills = JobPlanSkillSerializer(many=True, required=False)
    asset_class_name = serializers.CharField(
        source="asset_class.name", read_only=True, allow_null=True
    )
    plan_count = serializers.SerializerMethodField()

    class Meta:
        model = JobPlan
        fields = [
            "id",
            "code",
            "name",
            "description",
            "asset_class",
            "asset_class_name",
            "estimated_hours",
            "safety_instructions",
            "requires_loto",
            "status",
            "tasks",
            "parts",
            "skills",
            "plan_count",
        ]
        read_only_fields = ["id", "estimated_hours", "status"]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        organisation_id = _org(self)
        fields["asset_class"].queryset = AssetClass.objects.filter(organisation_id=organisation_id)
        return fields

    def get_plan_count(self, plan: JobPlan) -> int:
        return plan.pm_plans.filter(deleted_at__isnull=True).count()


class JobPlanViewSet(OrganisationScopedViewSet):
    """Gammes de maintenance : tâches, kit de pièces, compétences requises."""

    queryset = JobPlan.objects.select_related("asset_class").prefetch_related(
        "tasks__trade", "parts__item", "skills__skill"
    )
    serializer_class = JobPlanSerializer
    filterset_fields = ["status", "asset_class"]
    search_fields = ["code", "name"]
    ordering = ["code"]

    def get_required_permission(self) -> str | None:
        return {
            "list": "preventive.view_jobplan",
            "retrieve": "preventive.view_jobplan",
            "history": "preventive.view_jobplan",
            "create": "preventive.add_jobplan",
            "update": "preventive.change_jobplan",
            "partial_update": "preventive.change_jobplan",
            "destroy": "preventive.delete_jobplan",
            "activate": "preventive.change_jobplan",
            "obsolete": "preventive.change_jobplan",
        }.get(self.action)

    def _save(self, serializer, instance: JobPlan):
        data = dict(serializer.validated_data)
        tasks = data.pop("tasks", None)
        parts = data.pop("parts", None)
        skills = data.pop("skills", None)
        for field, value in data.items():
            setattr(instance, field, value)
        if not instance._state.adding:
            if tasks is None:
                tasks = [
                    {
                        "description": row.description,
                        "duration_hours": row.duration_hours,
                        "trade": row.trade,
                        "headcount": row.headcount,
                        "result_type": row.result_type,
                        "unit": row.unit,
                        "expected_min": row.expected_min,
                        "expected_max": row.expected_max,
                    }
                    for row in instance.tasks.all()
                ]
            if parts is None:
                parts = [
                    {"item": row.item, "quantity": row.quantity} for row in instance.parts.all()
                ]
            if skills is None:
                skills = [
                    {"skill": row.skill, "min_level": row.min_level}
                    for row in instance.skills.all()
                ]
        serializer.instance = job_plans.save_job_plan(
            instance,
            tasks=tasks or [],
            parts=parts or [],
            skills=skills or [],
            actor=self.request.user,
        )

    def perform_create(self, serializer):
        self._save(serializer, JobPlan(organisation_id=self.get_organisation_id()))

    def perform_update(self, serializer):
        self._save(serializer, serializer.instance)

    def perform_destroy(self, instance):
        if instance.pm_plans.exists():
            raise PermissionDenied("Cette gamme est utilisée par des plans préventifs.")
        instance.delete(user=self.request.user)

    @extend_schema(request=None, responses=JobPlanSerializer)
    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        plan = job_plans.activate(self.get_object(), actor=request.user)
        return Response(self.get_serializer(plan).data)

    @extend_schema(request=None, responses=JobPlanSerializer)
    @action(detail=True, methods=["post"])
    def obsolete(self, request, pk=None):
        plan = job_plans.make_obsolete(self.get_object(), actor=request.user)
        return Response(self.get_serializer(plan).data)


class PMTriggerSerializer(serializers.Serializer):
    trigger_type = serializers.ChoiceField(choices=["TIME", "METER", "CONDITION"])
    interval_value = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    interval_unit = serializers.ChoiceField(
        choices=["DAY", "WEEK", "MONTH", "YEAR"], required=False, allow_blank=True
    )
    schedule_mode = serializers.ChoiceField(choices=["FIXED", "FLOATING"], required=False)
    anchor_date = serializers.DateField(required=False, allow_null=True)
    meter = serializers.PrimaryKeyRelatedField(
        queryset=Meter.objects.all(), required=False, allow_null=True
    )
    meter_code = serializers.CharField(source="meter.code", read_only=True, allow_null=True)
    meter_interval = serializers.DecimalField(
        max_digits=14, decimal_places=1, required=False, allow_null=True
    )
    last_meter_value = serializers.DecimalField(
        max_digits=14, decimal_places=1, required=False, allow_null=True
    )
    # Lot 27.2 : préventif conditionnel.
    measurement_point = serializers.PrimaryKeyRelatedField(
        queryset=MeasurementPoint.objects.all(), required=False, allow_null=True
    )
    measurement_point_code = serializers.CharField(
        source="measurement_point.code", read_only=True, allow_null=True
    )
    condition_level = serializers.ChoiceField(
        choices=["WARNING", "ALARM"], required=False, allow_blank=True
    )


class PMPlanSerializer(serializers.ModelSerializer):
    triggers = PMTriggerSerializer(many=True)
    site_code = serializers.CharField(source="site.code", read_only=True)
    job_plan_code = serializers.CharField(source="job_plan.code", read_only=True)
    job_plan_name = serializers.CharField(source="job_plan.name", read_only=True)
    target_code = serializers.SerializerMethodField()
    target_name = serializers.SerializerMethodField()
    team_name = serializers.CharField(source="team.name", read_only=True, allow_null=True)
    open_work_orders = serializers.SerializerMethodField()

    class Meta:
        model = PMPlan
        fields = [
            "id",
            "site",
            "site_code",
            "code",
            "name",
            "job_plan",
            "job_plan_code",
            "job_plan_name",
            "asset",
            "location",
            "route",
            "target_code",
            "target_name",
            "wo_type",
            "priority",
            "team",
            "team_name",
            "lead_time_days",
            "skip_if_open",
            "status",
            "last_completed_on",
            "next_due_date",
            "opportunity_days",
            "opportunity_meter",
            "open_work_orders",
            "triggers",
        ]
        read_only_fields = [
            "id",
            "status",
            "last_completed_on",
            "next_due_date",
            "opportunity_days",
            "opportunity_meter",
        ]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        organisation_id = _org(self)
        fields["job_plan"].queryset = JobPlan.objects.filter(organisation_id=organisation_id)
        fields["asset"].queryset = Asset.objects.filter(site__organisation_id=organisation_id)
        fields["location"].queryset = Location.objects.filter(site__organisation_id=organisation_id)
        fields["route"].queryset = InspectionRoute.objects.filter(
            site__organisation_id=organisation_id
        )
        fields["wo_type"].queryset = LookupValue.objects.filter(
            organisation_id=organisation_id, domain="wo_type"
        )
        fields["team"].queryset = Team.objects.filter(site__organisation_id=organisation_id)
        if isinstance(self.instance, PMPlan):
            fields["site"].read_only = True
        return fields

    def get_target_code(self, plan: PMPlan) -> str:
        target = plan.asset or plan.location or plan.route
        return target.code if target is not None else ""

    def get_target_name(self, plan: PMPlan) -> str:
        target = plan.asset or plan.location or plan.route
        return target.name if target is not None else ""

    def get_open_work_orders(self, plan: PMPlan) -> int:
        annotated = getattr(plan, "open_count", None)  # liste : annotation (audit, défaut 130)
        if annotated is not None:
            return annotated
        return plan.work_orders.exclude(base_state__in=generation.FINISHED).count()


class PMOccurrenceSerializer(serializers.Serializer):
    date = serializers.DateField()
    status = serializers.ChoiceField(choices=["DONE", "LATE", "SKIPPED", "PLANNED", "FORECAST"])
    work_order = serializers.UUIDField(allow_null=True)
    work_order_code = serializers.CharField()
    done_on = serializers.DateField(allow_null=True)


class PMForecastRowSerializer(serializers.Serializer):
    plan = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    site_code = serializers.CharField()
    target_code = serializers.CharField()
    job_plan_code = serializers.CharField()
    status = serializers.CharField()
    occurrences = PMOccurrenceSerializer(many=True)


class PMForecastSummarySerializer(serializers.Serializer):
    due = serializers.IntegerField()
    done = serializers.IntegerField()
    late = serializers.IntegerField()
    skipped = serializers.IntegerField()
    rate = serializers.FloatField(allow_null=True)


class PMForecastSerializer(serializers.Serializer):
    start = serializers.DateField()
    months = serializers.ListField(child=serializers.CharField())
    rows = PMForecastRowSerializer(many=True)
    summary = PMForecastSummarySerializer()


class PMHistoryRowSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    pm_due_date = serializers.DateField()
    base_state = serializers.CharField()
    actual_end = serializers.DateTimeField(allow_null=True)


class PMScheduleSerializer(serializers.Serializer):
    next = serializers.ListField(child=serializers.DateField())
    history = PMHistoryRowSerializer(many=True)


def _forecast_start(raw: str | None) -> date:
    if raw:
        try:
            day = date.fromisoformat(raw)
        except ValueError:  # audit, défaut 134 : plus d'oubli silencieux
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"start": ["Date attendue (AAAA-MM-JJ)."]}) from None
        return day.replace(day=1)
    from django.utils import timezone

    return add_months(timezone.localdate().replace(day=1), -5)


class PMOpportunityMarginSerializer(serializers.Serializer):
    opportunity_days = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    opportunity_meter = serializers.DecimalField(
        max_digits=14, decimal_places=1, required=False, allow_null=True
    )


class MaintenanceTaskSerializer(serializers.Serializer):
    sequence = serializers.IntegerField()
    description = serializers.CharField()
    trade_name = serializers.CharField(allow_null=True)
    tool_label = serializers.CharField(allow_null=True)
    duration_hours = serializers.DecimalField(max_digits=6, decimal_places=2)
    headcount = serializers.IntegerField()
    priority = serializers.IntegerField(allow_null=True)


class MaintenancePartSerializer(serializers.Serializer):
    item_code = serializers.CharField()
    item_name = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    unit = serializers.CharField()


class MaintenancePlanSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    target_code = serializers.CharField()
    job_plan_code = serializers.CharField()
    job_plan_name = serializers.CharField()
    periodicity = serializers.CharField()
    periodicity_days = serializers.IntegerField(allow_null=True)
    next_due_date = serializers.DateField(allow_null=True)
    last_completed_on = serializers.DateField(allow_null=True)
    opportunity_days = serializers.IntegerField(allow_null=True)
    opportunity_meter = serializers.DecimalField(max_digits=14, decimal_places=1, allow_null=True)
    meter_unit = serializers.CharField(allow_null=True)
    priority = serializers.IntegerField()
    status = serializers.CharField()
    tasks = MaintenanceTaskSerializer(many=True)
    parts = MaintenancePartSerializer(many=True)


class MachineMaintenanceSerializer(serializers.Serializer):
    plans = MaintenancePlanSerializer(many=True)
    can_edit = serializers.BooleanField()


class PMPlanSummarySerializer(serializers.Serializer):
    overdue = serializers.IntegerField()
    week = serializers.IntegerField()
    month = serializers.IntegerField()
    suspended = serializers.IntegerField()


class PMPlanViewSet(SiteScopedViewSet):
    """Plans préventifs d'un site : gamme, cible, déclencheurs, prochaine échéance."""

    condition_schema = "pm_plans"

    queryset = PMPlan.objects.select_related(
        "site", "job_plan", "asset", "location", "route", "team", "wo_type"
    ).prefetch_related("triggers__meter", "triggers__measurement_point")
    serializer_class = PMPlanSerializer
    permission_map = {
        "list": "preventive.view_pmplan",
        "retrieve": "preventive.view_pmplan",
        "create": "preventive.add_pmplan",
        "update": "preventive.change_pmplan",
        "partial_update": "preventive.change_pmplan",
        "destroy": "preventive.delete_pmplan",
        "suspend": "preventive.change_pmplan",
        "resume": "preventive.change_pmplan",
        "generate": "preventive.change_pmplan",
        "opportunity": "preventive.change_pmplan",
        "forecast": "preventive.view_pmplan",
        "schedule": "preventive.view_pmplan",
        "summary": "preventive.view_pmplan",
    }
    filterset_fields = ["site", "status", "job_plan", "asset", "route"]

    def get_queryset(self):
        from django.db.models import Count, Q

        return (
            super()
            .get_queryset()
            .annotate(
                open_count=Count(
                    "work_orders",
                    filter=Q(work_orders__deleted_at__isnull=True)
                    & ~Q(work_orders__base_state__in=generation.FINISHED),
                    distinct=True,
                )
            )
        )

    search_fields = ["code", "name"]
    ordering = ["next_due_date", "code"]
    ordering_fields = ["next_due_date", "code", "last_completed_on"]

    @extend_schema(
        parameters=[
            OpenApiParameter("site", str, required=False),
            OpenApiParameter("where", str, required=False),
            OpenApiParameter("search", str, required=False),
        ],
        responses=PMPlanSummarySerializer,
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def summary(self, request):
        """Tuiles de la liste (bloc 5.1, E64) : en retard, sous 7 et 30 jours (plans actifs),
        suspendus ; mêmes filtres que la liste."""
        from django.utils import timezone

        from apps.preventive.conditions import due_q

        rows = self.filter_queryset(self.get_queryset()).order_by()
        today = timezone.localdate()
        active = rows.filter(status="ACTIVE")
        body = {
            "overdue": active.filter(due_q(["overdue"], today)).count(),
            "week": active.filter(due_q(["week"], today)).count(),
            "month": active.filter(due_q(["month"], today)).count(),
            "suspended": rows.filter(status="SUSPENDED").count(),
        }
        return Response(PMPlanSummarySerializer(body).data)

    def _save(self, serializer, instance: PMPlan):
        data = dict(serializer.validated_data)
        triggers = data.pop("triggers", None)
        for field, value in data.items():
            setattr(instance, field, value)
        if not has_site_perm(self.request.user, self.get_required_permission(), instance.site_id):
            raise PermissionDenied
        if triggers is None:
            triggers = list(instance.triggers.values())
            for row in triggers:
                row["meter"] = Meter.objects.filter(pk=row.pop("meter_id")).first()
                row["measurement_point"] = MeasurementPoint.objects.filter(
                    pk=row.pop("measurement_point_id")
                ).first()
        serializer.instance = plans.save_plan(instance, triggers=triggers, actor=self.request.user)

    def perform_create(self, serializer):
        self._save(serializer, PMPlan())

    def perform_update(self, serializer):
        self._save(serializer, serializer.instance)

    def perform_destroy(self, instance):
        instance.delete(user=self.request.user)

    def _status(self, value: str):
        plan = plans.set_status(self.get_object(), value, actor=self.request.user)
        return Response(self.get_serializer(plan).data)

    @extend_schema(request=None, responses=PMPlanSerializer)
    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        return self._status(PMPlanStatus.SUSPENDED)

    @extend_schema(request=None, responses=PMPlanSerializer)
    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        return self._status(PMPlanStatus.ACTIVE)

    @extend_schema(request=None, responses={201: None})
    @action(detail=True, methods=["post"])
    def generate(self, request, pk=None):
        """« Générer maintenant » : un OT tout de suite, même hors échéance."""
        plan = self.get_object()
        if plan.job_plan.status != JobPlanStatus.ACTIVE:
            raise PermissionDenied("La gamme n'est pas active.")
        work_order = generation.generate_now(plan, user=request.user)
        return Response(
            {"id": str(work_order.pk), "code": work_order.code}, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=PMOpportunityMarginSerializer, responses=PMPlanSerializer)
    @action(detail=True, methods=["patch"])
    def opportunity(self, request, pk=None):
        """Bloc 3.2 : marge avant l'échéance (fenêtre d'opportunité), vide = pas de fenêtre."""
        plan = self.get_object()
        payload = PMOpportunityMarginSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        plans.set_opportunity(
            plan,
            days=payload.validated_data.get("opportunity_days"),
            meter=payload.validated_data.get("opportunity_meter"),
            actor=request.user,
        )
        return Response(self.get_serializer(self.get_queryset().get(pk=plan.pk)).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("start", str, description="1er mois (AAAA-MM-JJ)"),
            OpenApiParameter("months", int),
            OpenApiParameter("site", str),
        ],
        responses=PMForecastSerializer,
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def forecast(self, request):
        """Prévisionnel : échéances réalisées, en retard, sautées, prévues et projetées."""
        rows = self.get_queryset()
        if request.query_params.get("site"):
            rows = rows.filter(site_id=request.query_params["site"])
        try:
            months = min(max(int(request.query_params.get("months", 12)), 1), 24)
        except ValueError:
            months = 12
        start = _forecast_start(request.query_params.get("start"))
        rows = forecast.prefetch(rows)
        return Response(
            PMForecastSerializer(forecast.forecast(list(rows), start=start, months=months)).data
        )

    @extend_schema(responses=PMScheduleSerializer)
    @action(detail=True, methods=["get"])
    def schedule(self, request, pk=None):
        """Les 5 prochaines échéances et les derniers OT du plan."""
        return Response(PMScheduleSerializer(forecast.plan_schedule(self.get_object())).data)


class RouteStopSerializer(serializers.Serializer):
    sequence = serializers.IntegerField(read_only=True)
    asset = serializers.PrimaryKeyRelatedField(queryset=Asset.objects.all())
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    instructions = serializers.CharField(required=False, allow_blank=True)


class InspectionRouteSerializer(serializers.ModelSerializer):
    stops = RouteStopSerializer(many=True)
    site_code = serializers.CharField(source="site.code", read_only=True)
    location_code = serializers.CharField(source="location.code", read_only=True)
    location_name = serializers.CharField(source="location.name", read_only=True)
    plan_count = serializers.SerializerMethodField()

    class Meta:
        model = InspectionRoute
        fields = [
            "id",
            "site",
            "site_code",
            "code",
            "name",
            "description",
            "location",
            "location_code",
            "location_name",
            "stops",
            "plan_count",
        ]
        read_only_fields = ["id"]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        organisation_id = _org(self)
        fields["location"].queryset = Location.objects.filter(site__organisation_id=organisation_id)
        fields["stops"].child.fields["asset"].queryset = Asset.objects.filter(
            site__organisation_id=organisation_id
        )
        if isinstance(self.instance, InspectionRoute):
            fields["site"].read_only = True
        return fields

    def get_plan_count(self, route: InspectionRoute) -> int:
        return route.pm_plans.count()


class InspectionRouteViewSet(SiteScopedViewSet):
    """Routes d'inspection d'un site : machines visitées dans l'ordre (lot 16.2)."""

    queryset = InspectionRoute.objects.select_related("site", "location").prefetch_related(
        "stops__asset"
    )
    serializer_class = InspectionRouteSerializer
    permission_map = {
        "list": "preventive.view_inspectionroute",
        "retrieve": "preventive.view_inspectionroute",
        "create": "preventive.add_inspectionroute",
        "update": "preventive.change_inspectionroute",
        "partial_update": "preventive.change_inspectionroute",
        "destroy": "preventive.delete_inspectionroute",
    }
    filterset_fields = ["site"]
    search_fields = ["code", "name"]
    ordering = ["code"]

    def _save(self, serializer, instance: InspectionRoute):
        data = dict(serializer.validated_data)
        stops = data.pop("stops", None)
        for field, value in data.items():
            setattr(instance, field, value)
        if not has_site_perm(self.request.user, self.get_required_permission(), instance.site_id):
            raise PermissionDenied
        if stops is None:
            stops = [
                {"asset": stop.asset, "instructions": stop.instructions}
                for stop in instance.stops.select_related("asset")
            ]
        serializer.instance = routes.save_route(instance, stops=stops, actor=self.request.user)

    def perform_create(self, serializer):
        self._save(serializer, InspectionRoute())

    def perform_update(self, serializer):
        self._save(serializer, serializer.instance)

    def perform_destroy(self, instance):
        if instance.pm_plans.exists():
            raise PermissionDenied("Des plans préventifs utilisent cette route.")
        instance.delete(user=self.request.user)


class TemplatePmPlanSerializer(serializers.ModelSerializer):
    job_plan_code = serializers.CharField(source="job_plan.code", read_only=True)
    job_plan_name = serializers.CharField(source="job_plan.name", read_only=True)

    class Meta:
        model = TemplatePmPlan
        fields = [
            "id",
            "job_plan",
            "job_plan_code",
            "job_plan_name",
            "wo_type",
            "trigger_type",
            "interval_value",
            "interval_unit",
            "meter_interval",
            "lead_time_days",
        ]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        organisation_id = _org(self)
        fields["job_plan"].queryset = JobPlan.objects.filter(organisation_id=organisation_id)
        fields["wo_type"].queryset = LookupValue.objects.filter(
            organisation_id=organisation_id, domain="wo_type"
        )
        return fields


class TemplatePmPlanViewSet(TemplateNodeViewSet):
    """Plans préventifs d'un modèle (lot 16.2) ; mêmes droits que le modèle, brouillon seul."""

    serializer_class = TemplatePmPlanSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TemplatePmPlan.objects.none()
        return TemplatePmPlan.objects.filter(template=self.get_template()).select_related(
            "job_plan", "wo_type"
        )

    def list(self, request, *args, **kwargs):
        return Response(self.get_serializer(self.get_queryset(), many=True).data)

    def perform_create(self, serializer):
        serializer.instance = pm_templates.add_template_plan(
            self.get_template(), user=self.request.user, **serializer.validated_data
        )

    def perform_update(self, serializer):
        serializer.instance = pm_templates.update_template_plan(
            serializer.instance, user=self.request.user, **serializer.validated_data
        )

    def perform_destroy(self, instance):
        pm_templates.delete_template_plan(instance)


class MachineMaintenanceView(APIView):
    """`GET /assets/{id}/maintenance/` (bloc 3.2) : plans de la machine et de ses composants,
    actions de leur gamme (métier, outillage, temps, priorité) et marge de chaque plan."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=MachineMaintenanceSerializer)
    def get(self, request, pk):
        from apps.preventive.selectors import machine_maintenance

        asset = Asset.objects.filter(
            pk=pk, site__organisation_id=request.user.organisation_id
        ).first()
        if asset is None or not has_site_perm(
            request.user, "preventive.view_pmplan", asset.site_id
        ):
            raise Http404
        data = {
            "plans": machine_maintenance(asset),
            "can_edit": has_site_perm(request.user, "preventive.change_pmplan", asset.site_id),
        }
        return Response(MachineMaintenanceSerializer(data).data)


class OpportunityCandidateSerializer(serializers.Serializer):
    pm_plan = serializers.UUIDField(source="plan.pk")
    code = serializers.CharField(source="plan.code")
    name = serializers.CharField(source="plan.name")
    target_code = serializers.CharField(source="plan.asset.code")
    schedule_mode = serializers.SerializerMethodField()
    due_date = serializers.DateField()
    days_left = serializers.IntegerField()
    overdue = serializers.BooleanField()
    meter_left = serializers.DecimalField(max_digits=14, decimal_places=1, allow_null=True)
    next_if_kept = serializers.DateField(allow_null=True)
    next_if_reset = serializers.DateField(allow_null=True)

    def get_schedule_mode(self, row) -> str | None:
        modes = [t.schedule_mode for t in row.plan.triggers.all() if t.trigger_type == "TIME"]
        return modes[0] if modes else None


class AcceptedOpportunitySerializer(serializers.Serializer):
    pm_plan = serializers.UUIDField(source="pm_plan_id")
    code = serializers.CharField(source="pm_plan.code")
    name = serializers.CharField(source="pm_plan.name")
    due_date = serializers.DateField()
    keep_anchor = serializers.BooleanField()
    applied_at = serializers.DateTimeField(allow_null=True)


class WorkOrderOpportunitiesSerializer(serializers.Serializer):
    candidates = OpportunityCandidateSerializer(many=True)
    accepted = AcceptedOpportunitySerializer(many=True)
    can_accept = serializers.BooleanField()


class AcceptOpportunitySerializer(serializers.Serializer):
    pm_plan = serializers.UUIDField()
    keep_anchor = serializers.BooleanField(default=True)


class WorkOrderOpportunitiesView(APIView):
    """`/work-orders/{id}/opportunities/` (bloc 3.2) : préventives à réaliser pendant ce
    correctif (marge du plan atteinte ou échéance dépassée) ; POST pour en accepter une."""

    permission_classes = [IsAuthenticated]

    def _work_order(self, request, pk):
        from apps.work.models import WorkOrder

        order = (
            WorkOrder.objects.filter(pk=pk, organisation_id=request.user.organisation_id)
            .select_related("asset", "wo_type", "site")
            .first()
        )
        if order is None or not has_site_perm(request.user, "work.view_workorder", order.site_id):
            raise Http404
        return order

    def _data(self, request, order) -> dict:
        from apps.preventive.services import opportunity

        return {
            "candidates": opportunity.candidates(order),
            "accepted": order.pm_opportunities.select_related("pm_plan").order_by("due_date"),
            "can_accept": opportunity.can_accept(request.user, order),
        }

    @extend_schema(responses=WorkOrderOpportunitiesSerializer)
    def get(self, request, pk):
        order = self._work_order(request, pk)
        return Response(WorkOrderOpportunitiesSerializer(self._data(request, order)).data)

    @extend_schema(request=AcceptOpportunitySerializer, responses=WorkOrderOpportunitiesSerializer)
    def post(self, request, pk):
        from apps.preventive.services import opportunity

        order = self._work_order(request, pk)
        payload = AcceptOpportunitySerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        plan = PMPlan.objects.filter(pk=payload.validated_data["pm_plan"], site=order.site).first()
        if plan is None:
            raise Http404
        opportunity.accept(
            order, plan, keep_anchor=payload.validated_data["keep_anchor"], user=request.user
        )
        order.refresh_from_db()
        return Response(
            WorkOrderOpportunitiesSerializer(self._data(request, order)).data,
            status=status.HTTP_201_CREATED,
        )
