"""API des compétences, de la matrice de polyvalence et de la formation machine (lot 14.1).

Niveaux et formations : lecture selon les droits de la fiche de la personne (`visible_employees`),
écriture contrôlée par les services (site de la personne, ou chef de son équipe)."""

from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.base import OrganisationScopedViewSet
from apps.core.models import Site
from apps.core.rbac import has_site_perm
from apps.people.api.access import CanReadEmployees, visible_employees
from apps.people.models import (
    Employee,
    EmployeeSkill,
    JobTitle,
    MachineQualification,
    Skill,
    TargetSkillLevel,
    Trade,
)
from apps.people.selectors import skills as selectors
from apps.people.services import skills as services

READ_LEVELS = "people.view_employeeskill"
FILTERS = [
    OpenApiParameter("site", OpenApiTypes.UUID),
    OpenApiParameter("team", OpenApiTypes.UUID),
    OpenApiParameter("trade", OpenApiTypes.UUID),
]


def _permissions(model: str) -> dict[str, str]:
    view = f"people.view_{model}"
    change = f"people.change_{model}"
    return {
        "list": view,
        "retrieve": view,
        "create": f"people.add_{model}",
        "update": change,
        "partial_update": change,
        "destroy": f"people.delete_{model}",
    }


class SkillSerializer(serializers.ModelSerializer):
    trade_code = serializers.CharField(source="trade.code", read_only=True, allow_null=True)

    class Meta:
        model = Skill
        fields = ["id", "code", "name", "trade", "trade_code", "is_critical"]
        read_only_fields = ["id"]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        organisation_id = getattr(getattr(request, "user", None), "organisation_id", None)
        fields["trade"].queryset = Trade.objects.filter(organisation_id=organisation_id)
        return fields


class SkillMatrixSkillSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    trade_code = serializers.CharField(allow_blank=True)
    is_critical = serializers.BooleanField()


class SkillMatrixPersonSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    employee_number = serializers.CharField()
    team_name = serializers.CharField(allow_blank=True)
    job_title_name = serializers.CharField(allow_blank=True)


class SkillMatrixCellSerializer(serializers.Serializer):
    skill = serializers.UUIDField()
    level = serializers.IntegerField(allow_null=True)
    target = serializers.IntegerField(allow_null=True)


class SkillMatrixRowSerializer(serializers.Serializer):
    employee = SkillMatrixPersonSerializer()
    cells = SkillMatrixCellSerializer(many=True)


class SkillMatrixSerializer(serializers.Serializer):
    skills = SkillMatrixSkillSerializer(many=True)
    rows = SkillMatrixRowSerializer(many=True)


class SkillGapSerializer(serializers.Serializer):
    employee = SkillMatrixPersonSerializer()
    skill = SkillMatrixSkillSerializer()
    level = serializers.IntegerField(allow_null=True)
    target = serializers.IntegerField()
    gap = serializers.IntegerField()


class SkillHolderSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()


class SkillSingleHolderSerializer(serializers.Serializer):
    skill = SkillMatrixSkillSerializer()
    holders = SkillHolderSerializer(many=True)


def _skill_dict(skill: Skill) -> dict:
    return {
        "id": skill.pk,
        "code": skill.code,
        "name": skill.name,
        "trade_code": skill.trade.code if skill.trade_id else "",
        "is_critical": skill.is_critical,
    }


def _person_dict(person: Employee) -> dict:
    return {
        "id": person.pk,
        "full_name": person.full_name,
        "employee_number": person.employee_number,
        "team_name": person.team.name if person.team_id else "",
        "job_title_name": person.job_title.name if person.job_title_id else "",
    }


class SkillViewSet(OrganisationScopedViewSet):
    """Référentiel des compétences ; matrice de polyvalence, écarts, détenteurs uniques."""

    queryset = Skill.objects.select_related("trade")
    serializer_class = SkillSerializer
    permission_map = {
        **_permissions("skill"),
        "matrix": READ_LEVELS,
        "gaps": READ_LEVELS,
        "single_holder": READ_LEVELS,
    }
    filterset_fields = ["trade", "is_critical"]
    search_fields = ["code", "name"]
    ordering = ["code"]

    def perform_create(self, serializer):
        serializer.instance = services.save_skill(
            Skill(organisation_id=self.get_organisation_id(), **serializer.validated_data),
            actor=self.request.user,
        )

    def perform_update(self, serializer):
        skill = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(skill, field, value)
        services.save_skill(skill, actor=self.request.user)

    def perform_destroy(self, instance):
        services.delete_skill(instance, actor=self.request.user)

    def _scope(self, request):
        people = visible_employees(request.user).filter(deleted_at__isnull=True)
        skills = Skill.objects.filter(organisation_id=request.user.organisation_id)
        params = request.query_params
        if params.get("site"):
            people = people.filter(site_id=params["site"])
        if params.get("team"):
            people = people.filter(team_id=params["team"])
        if params.get("trade"):
            skills = skills.filter(trade_id=params["trade"])
        return people, skills

    @extend_schema(parameters=FILTERS, responses=SkillMatrixSerializer)
    @action(detail=False, methods=["get"], pagination_class=None)
    def matrix(self, request):
        people, skills = self._scope(request)
        return Response(SkillMatrixSerializer(selectors.matrix(people, skills)).data)

    @extend_schema(parameters=FILTERS, responses=SkillGapSerializer(many=True))
    @action(detail=False, methods=["get"], pagination_class=None)
    def gaps(self, request):
        people, skills = self._scope(request)
        rows = [
            {**row, "employee": _person_dict(row["employee"]), "skill": _skill_dict(row["skill"])}
            for row in selectors.gaps(people, skills)
        ]
        return Response(SkillGapSerializer(rows, many=True).data)

    @extend_schema(
        parameters=[OpenApiParameter("site", OpenApiTypes.UUID)],
        responses=SkillSingleHolderSerializer(many=True),
    )
    @action(detail=False, methods=["get"], url_path="single-holder", pagination_class=None)
    def single_holder(self, request):
        site = None
        if request.query_params.get("site"):
            site = Site.objects.filter(
                organisation_id=request.user.organisation_id, pk=request.query_params["site"]
            ).first()
        rows = [
            {
                "skill": _skill_dict(row["skill"]),
                "holders": [{"id": p.pk, "full_name": p.full_name} for p in row["holders"]],
            }
            for row in selectors.single_holders(request.user.organisation, site=site)
        ]
        return Response(SkillSingleHolderSerializer(rows, many=True).data)


class EmployeeSkillSerializer(serializers.ModelSerializer):
    skill_code = serializers.CharField(source="skill.code", read_only=True)
    skill_name = serializers.CharField(source="skill.name", read_only=True)
    assessed_by_name = serializers.CharField(
        source="assessed_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = EmployeeSkill
        fields = [
            "id",
            "employee",
            "skill",
            "skill_code",
            "skill_name",
            "level",
            "assessed_on",
            "assessed_by_name",
        ]


class SetLevelSerializer(serializers.Serializer):
    employee = serializers.UUIDField()
    skill = serializers.UUIDField()
    level = serializers.IntegerField(min_value=1, max_value=4, allow_null=True)
    assessed_on = serializers.DateField(required=False, allow_null=True)


class EmployeeSkillViewSet(viewsets.ReadOnlyModelViewSet):
    """Niveaux des personnes visibles ; `PUT set/` évalue (ou efface) un niveau."""

    permission_classes = [IsAuthenticated, CanReadEmployees]
    serializer_class = EmployeeSkillSerializer
    filterset_fields = ["employee", "skill"]
    ordering = ["skill__code"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return EmployeeSkill.objects.none()
        return EmployeeSkill.objects.select_related("skill", "assessed_by").filter(
            employee__in=visible_employees(self.request.user)
        )

    @extend_schema(request=SetLevelSerializer, responses=EmployeeSkillSerializer)
    @action(detail=False, methods=["put"], url_path="set")
    def set_level(self, request):
        payload = SetLevelSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        employee = visible_employees(request.user).filter(pk=payload.validated_data["employee"])
        employee = employee.first()
        skill = Skill.objects.filter(
            organisation_id=request.user.organisation_id, pk=payload.validated_data["skill"]
        ).first()
        if employee is None or skill is None:
            raise serializers.ValidationError({"employee": ["Personne ou compétence inconnue."]})
        row = services.set_level(
            employee,
            skill,
            payload.validated_data["level"],
            actor=request.user,
            assessed_on=payload.validated_data.get("assessed_on"),
        )
        if row is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(EmployeeSkillSerializer(row).data)


class TargetSkillLevelSerializer(serializers.ModelSerializer):
    skill_code = serializers.CharField(source="skill.code", read_only=True)
    job_title_name = serializers.CharField(source="job_title.name", read_only=True)

    class Meta:
        model = TargetSkillLevel
        fields = ["id", "job_title", "job_title_name", "skill", "skill_code", "target_level"]
        read_only_fields = ["id"]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        organisation_id = getattr(getattr(request, "user", None), "organisation_id", None)
        fields["job_title"].queryset = JobTitle.objects.filter(organisation_id=organisation_id)
        fields["skill"].queryset = Skill.objects.filter(organisation_id=organisation_id)
        return fields


class TargetSkillLevelViewSet(OrganisationScopedViewSet):
    """Niveaux cibles par fonction (référentiel de l'organisation)."""

    queryset = TargetSkillLevel.objects.select_related("job_title", "skill")
    serializer_class = TargetSkillLevelSerializer
    permission_map = _permissions("targetskilllevel")
    organisation_lookup = "job_title__organisation"
    sets_organisation = False
    filterset_fields = ["job_title", "skill"]
    ordering = ["job_title__name", "skill__code"]

    def perform_create(self, serializer):
        data = serializer.validated_data
        serializer.instance = services.save_target(
            data["job_title"], data["skill"], data["target_level"], actor=self.request.user
        )

    def perform_update(self, serializer):
        row = serializer.instance
        services.save_target(
            row.job_title,
            row.skill,
            serializer.validated_data.get("target_level", row.target_level),
            actor=self.request.user,
        )


class MachineQualificationSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    authorized_by_name = serializers.CharField(
        source="authorized_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = MachineQualification
        fields = [
            "id",
            "employee",
            "employee_name",
            "asset",
            "asset_code",
            "asset_name",
            "level",
            "trained_on",
            "authorized_by_name",
            "valid_until",
        ]
        read_only_fields = ["id"]
        validators = []

    def get_fields(self):
        fields = super().get_fields()
        from apps.assets.models import Asset

        request = self.context.get("request")
        user = getattr(request, "user", None)
        organisation_id = getattr(user, "organisation_id", None)
        fields["employee"].queryset = (
            visible_employees(user)
            if user is not None and user.is_authenticated
            else Employee.objects.none()
        )
        fields["asset"].queryset = Asset.objects.filter(site__organisation_id=organisation_id)
        if isinstance(self.instance, MachineQualification):
            fields["employee"].read_only = True
            fields["asset"].read_only = True
        return fields


class MachineQualificationViewSet(viewsets.ModelViewSet):
    """Personnes formées ou autorisées sur une machine."""

    permission_classes = [IsAuthenticated, CanReadEmployees]
    serializer_class = MachineQualificationSerializer
    filterset_fields = ["employee", "asset", "level"]
    ordering = ["asset__code"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return MachineQualification.objects.none()
        return MachineQualification.objects.select_related(
            "employee", "asset", "authorized_by"
        ).filter(employee__in=visible_employees(self.request.user))

    def perform_create(self, serializer):
        serializer.instance = services.save_qualification(
            MachineQualification(**serializer.validated_data), actor=self.request.user
        )

    def perform_update(self, serializer):
        row = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(row, field, value)
        services.save_qualification(row, actor=self.request.user)

    def perform_destroy(self, instance):
        services.delete_qualification(instance, actor=self.request.user)


class AssetQualificationsView(APIView):
    """`GET /assets/{id}/qualifications/` : intervenants formés ou autorisés sur la machine."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=MachineQualificationSerializer(many=True))
    def get(self, request, pk):
        from apps.assets.models import Asset

        asset = Asset.objects.filter(pk=pk, site__organisation_id=request.user.organisation_id)
        asset = asset.first()
        if asset is None or not has_site_perm(request.user, "assets.view_asset", asset.site_id):
            raise Http404
        rows = MachineQualification.objects.filter(asset=asset).select_related(
            "employee", "asset", "authorized_by"
        )
        rows = rows.order_by("level", "employee__last_name")  # « Autorisé » d'abord
        data = MachineQualificationSerializer(rows, many=True, context={"request": request}).data
        return Response(data)
