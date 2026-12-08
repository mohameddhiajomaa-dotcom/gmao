"""API des formations (lot 24.1, SPEC 9.6, règle 20, E79).

Formations : portée « ses sites » (`view_training`) ; participations : seulement celles des fiches
visibles (`visible_employees` : le technicien voit les siennes, le chef d'équipe son équipe)."""

import django_filters
from django.db.models import Count
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.base import SiteScopedViewSet
from apps.core.models import Company, Site
from apps.core.rbac import has_perm_somewhere, site_access
from apps.people.api.access import visible_employees
from apps.people.models import (
    CertificationType,
    EmployeeStatus,
    Skill,
    Training,
    TrainingBudget,
    TrainingParticipation,
    TrainingResult,
)
from apps.people.services import trainings as services

VIEW = "people.view_training"
VIEW_PARTICIPATION = "people.view_trainingparticipation"
PID = OpenApiParameter("pid", OpenApiTypes.UUID, OpenApiParameter.PATH)


class TrainingSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    provider_label = serializers.SerializerMethodField()
    skill_name = serializers.CharField(source="skill.name", read_only=True, allow_null=True)
    certification_type_code = serializers.CharField(
        source="certification_type.code", read_only=True, allow_null=True
    )
    participant_count = serializers.IntegerField(read_only=True, default=0)
    plan_year = serializers.IntegerField(required=False, allow_null=True)

    class Meta:
        model = Training
        fields = [
            "id",
            "site",
            "site_code",
            "title",
            "provider",
            "provider_name",
            "provider_label",
            "plan_year",
            "starts_on",
            "ends_on",
            "duration_hours",
            "cost",
            "status",
            "skill",
            "skill_name",
            "target_level",
            "certification_type",
            "certification_type_code",
            "notes",
            "participant_count",
        ]
        read_only_fields = ["id", "status"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            org = user.organisation_id
            fields["provider"].queryset = Company.objects.filter(organisation_id=org)
            fields["skill"].queryset = Skill.objects.filter(organisation_id=org)
            fields["certification_type"].queryset = CertificationType.objects.filter(
                organisation_id=org
            )
        if isinstance(self.instance, Training):
            fields["site"].read_only = True
        return fields

    def get_provider_label(self, training) -> str:
        return training.provider.name if training.provider_id else training.provider_name


class ParticipationSerializer(serializers.ModelSerializer):
    training_title = serializers.CharField(source="training.title", read_only=True)
    training_starts_on = serializers.DateField(source="training.starts_on", read_only=True)
    training_status = serializers.CharField(source="training.status", read_only=True)
    training_duration_hours = serializers.DecimalField(
        source="training.duration_hours", max_digits=6, decimal_places=2, read_only=True
    )
    provider_label = serializers.SerializerMethodField()
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    validated_by_name = serializers.CharField(
        source="validated_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = TrainingParticipation
        fields = [
            "id",
            "training",
            "training_title",
            "training_starts_on",
            "training_status",
            "training_duration_hours",
            "provider_label",
            "employee",
            "employee_name",
            "employee_number",
            "result",
            "evaluation",
            "comment",
            "validated_by_name",
            "validated_at",
            "applied",
        ]
        read_only_fields = fields

    def get_provider_label(self, row) -> str:
        training = row.training
        return training.provider.name if training.provider_id else training.provider_name


class EnrolSerializer(serializers.Serializer):
    employees = serializers.ListField(child=serializers.UUIDField(), allow_empty=True)


class ValidateSerializer(serializers.Serializer):
    result = serializers.ChoiceField(
        choices=[
            (TrainingResult.PASSED, TrainingResult.PASSED.label),
            (TrainingResult.FAILED, TrainingResult.FAILED.label),
            (TrainingResult.ATTENDED, TrainingResult.ATTENDED.label),
        ]
    )
    evaluation = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=5)
    comment = serializers.CharField(required=False, allow_blank=True)


class TrainingFilter(django_filters.FilterSet):
    year = django_filters.NumberFilter(field_name="plan_year")
    employee = django_filters.UUIDFilter(field_name="participations__employee")

    class Meta:
        model = Training
        fields = ["site", "status", "skill", "certification_type"]


def _participations(user):
    return TrainingParticipation.objects.filter(
        employee__in=visible_employees(user)
    ).select_related("training__provider", "employee", "validated_by")


class TrainingViewSet(SiteScopedViewSet):
    """Formations des sites lisibles ; participants : `…/participants/`, validation (règle 20)."""

    queryset = Training.objects.select_related(
        "site", "provider", "skill", "certification_type"
    ).distinct()
    serializer_class = TrainingSerializer
    http_method_names = ["get", "post", "patch", "head", "options", "delete"]
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": "people.add_training",
        "partial_update": "people.change_training",
        "complete": "people.change_training",
        "cancel": "people.change_training",
        "participants": VIEW_PARTICIPATION,
        "remove_participant": "people.delete_trainingparticipation",
        "validate_participant": "people.validate_trainingparticipation",
    }
    filterset_class = TrainingFilter
    search_fields = ["title", "provider_name", "provider__name"]
    ordering = ["-starts_on", "title"]

    def get_required_permission(self):
        if self.action == "participants" and self.request.method == "POST":
            return "people.add_trainingparticipation"
        if self.action == "destroy":
            return None
        return super().get_required_permission()

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .annotate(participant_count=Count("participations", distinct=True))
        )

    def destroy(self, request, *args, **kwargs):
        return Response(status=status.HTTP_405_METHOD_NOT_ALLOWED)

    def perform_create(self, serializer):
        serializer.instance = services.save_training(
            Training(**serializer.validated_data), actor=self.request.user
        )

    def perform_update(self, serializer):
        training = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(training, field, value)
        serializer.instance = services.save_training(training, actor=self.request.user)

    def _training_data(self, training):
        return self.get_serializer(self.get_queryset().get(pk=training.pk)).data

    @extend_schema(request=None, responses=TrainingSerializer)
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        return Response(
            self._training_data(services.complete(self.get_object(), actor=request.user))
        )

    @extend_schema(request=None, responses=TrainingSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return Response(self._training_data(services.cancel(self.get_object(), actor=request.user)))

    @extend_schema(methods=["GET"], request=None, responses=ParticipationSerializer(many=True))
    @extend_schema(
        methods=["POST"],
        request=EnrolSerializer,
        responses={201: ParticipationSerializer(many=True)},
    )
    @action(detail=True, methods=["get", "post"], pagination_class=None)
    def participants(self, request, pk=None):
        training = self.get_object()
        if request.method == "POST":
            payload = EnrolSerializer(data=request.data)
            payload.is_valid(raise_exception=True)
            people = list(
                visible_employees(request.user).filter(pk__in=payload.validated_data["employees"])
            )
            created = services.add_participants(training, people, actor=request.user)
            rows = _participations(request.user).filter(pk__in=[row.pk for row in created])
            return Response(ParticipationSerializer(rows, many=True).data, status=201)
        rows = (
            _participations(request.user)
            .filter(training=training)
            .order_by("employee__last_name", "employee__first_name")
        )
        return Response(ParticipationSerializer(rows, many=True).data)

    def _participation(self, request, pid):
        training = self.get_object()
        return get_object_or_404(_participations(request.user), pk=pid, training=training)

    @extend_schema(request=None, responses={204: None}, parameters=[PID])
    @action(detail=True, methods=["delete"], url_path=r"participants/(?P<pid>[^/.]+)")
    def remove_participant(self, request, pk=None, pid=None):
        services.remove_participant(self._participation(request, pid), actor=request.user)
        return Response(status=204)

    @extend_schema(request=ValidateSerializer, responses=ParticipationSerializer, parameters=[PID])
    @action(detail=True, methods=["post"], url_path=r"participants/(?P<pid>[^/.]+)/validate")
    def validate_participant(self, request, pk=None, pid=None):
        payload = ValidateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        row = services.validate(
            self._participation(request, pid), actor=request.user, **payload.validated_data
        )
        return Response(ParticipationSerializer(_participations(request.user).get(pk=row.pk)).data)


class ParticipationFilter(django_filters.FilterSet):
    class Meta:
        model = TrainingParticipation
        fields = ["employee", "training", "result"]


class TrainingParticipationViewSet(SiteScopedViewSet):
    """Historique des formations d'une personne (fiches visibles seulement)."""

    queryset = TrainingParticipation.objects.select_related(
        "training__provider", "employee", "validated_by"
    )
    serializer_class = ParticipationSerializer
    http_method_names = ["get", "head", "options"]
    permission_map = {"list": VIEW_PARTICIPATION, "retrieve": VIEW_PARTICIPATION}
    site_id_lookup = "training__site_id"
    organisation_lookup = "training__site__organisation"
    filterset_class = ParticipationFilter
    ordering = ["-training__starts_on"]

    def get_queryset(self):
        return super().get_queryset().filter(employee__in=visible_employees(self.request.user))


class TrainingBudgetSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)

    class Meta:
        model = TrainingBudget
        fields = ["id", "site", "site_code", "year", "amount"]
        read_only_fields = ["id"]


class TrainingBudgetViewSet(SiteScopedViewSet):
    queryset = TrainingBudget.objects.select_related("site")
    serializer_class = TrainingBudgetSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    permission_map = {
        "list": "people.view_trainingbudget",
        "retrieve": "people.view_trainingbudget",
        "create": "people.add_trainingbudget",
        "partial_update": "people.change_trainingbudget",
        "destroy": "people.delete_trainingbudget",
    }
    filterset_fields = ["site", "year"]
    ordering = ["-year"]

    def perform_create(self, serializer):
        site = serializer.validated_data["site"]
        if TrainingBudget.objects.filter(
            site=site, year=serializer.validated_data["year"]
        ).exists():
            raise serializers.ValidationError({"year": ["Un budget existe déjà pour cette année."]})
        serializer.save(
            organisation_id=site.organisation_id,
            created_by=self.request.user,
            updated_by=self.request.user,
        )

    def perform_destroy(self, instance):
        instance.delete()


class TrainingNeedSerializer(serializers.Serializer):
    employee = serializers.UUIDField(source="employee.pk")
    employee_name = serializers.CharField(source="employee.full_name")
    employee_number = serializers.CharField(source="employee.employee_number")
    skill = serializers.UUIDField(source="skill.pk")
    skill_name = serializers.CharField(source="skill.name")
    level = serializers.IntegerField()
    target = serializers.IntegerField()
    covered = serializers.BooleanField()


class TrainingPlanSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    budget = serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True)
    committed = serializers.DecimalField(max_digits=14, decimal_places=3)
    remaining = serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True)
    needs = TrainingNeedSerializer(many=True)
    trainings = TrainingSerializer(many=True)


class TrainingPlanView(APIView):
    """Plan de formation d'une année : besoins issus des écarts, formations, budget (SPEC 9.6)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("year", int, required=True),
            OpenApiParameter("site", str, required=False),
        ],
        responses=TrainingPlanSerializer,
    )
    def get(self, request):
        user = request.user
        if not has_perm_somewhere(user, VIEW):
            raise PermissionDenied
        try:
            year = int(request.query_params.get("year", ""))
        except ValueError as error:
            raise serializers.ValidationError({"year": ["Année attendue."]}) from error
        access = site_access(user, VIEW)
        sites = Site.objects.filter(organisation_id=user.organisation_id)
        if not access.all_sites:
            sites = sites.filter(pk__in=access.site_ids)
        if request.query_params.get("site"):
            sites = sites.filter(pk=request.query_params["site"])
        site_ids = list(sites.values_list("pk", flat=True))
        people = (
            visible_employees(user)
            .filter(site_id__in=site_ids, status=EmployeeStatus.ACTIVE)
            .select_related("job_title")
            .order_by("last_name", "first_name")
        )
        result = services.plan(site_ids=site_ids, year=year, people=list(people))
        result["trainings"] = (
            TrainingViewSet.queryset.filter(pk__in=result["trainings"].values("pk"))
            .annotate(participant_count=Count("participations", distinct=True))
            .order_by("starts_on")
        )
        return Response(TrainingPlanSerializer(result, context={"request": request}).data)
