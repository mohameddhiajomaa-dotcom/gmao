from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assets.models import CriticalityAssessment, CriticalityGrid
from apps.assets.models.criticality import CRITERIA
from apps.assets.services import criticality as criticality_services
from apps.common.exceptions import BusinessRuleError
from apps.core.api.audit_serializers import AuditActorSerializer
from apps.core.api.base import HasOrganisationPermission


class CriterionSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()
    weight = serializers.IntegerField()


class CriticalityGridSerializer(serializers.ModelSerializer):
    criteria = serializers.SerializerMethodField()

    class Meta:
        model = CriticalityGrid
        fields = ["criteria", "threshold_a", "threshold_b", "updated_at"]

    @extend_schema_field(CriterionSerializer(many=True))
    def get_criteria(self, grid: CriticalityGrid) -> list[dict]:
        rows = [
            {"code": code, "label": str(label), "weight": grid.weights.get(code, 0)}
            for code, label in CRITERIA
        ]
        return CriterionSerializer(rows, many=True).data


class CriticalityGridInputSerializer(serializers.Serializer):
    weights = serializers.DictField(child=serializers.IntegerField())
    threshold_a = serializers.DecimalField(max_digits=4, decimal_places=2)
    threshold_b = serializers.DecimalField(max_digits=4, decimal_places=2)


class CriticalityGridView(APIView):
    """Grille de criticité de l'organisation (poids des 5 critères, seuils A et B)."""

    permission_classes = [IsAuthenticated, HasOrganisationPermission]
    http_method_names = ["get", "put", "head", "options"]

    def get_required_permission(self) -> str:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return "assets.view_criticalitygrid"
        return "assets.change_criticalitygrid"

    def _grid(self, request) -> CriticalityGrid:
        organisation = getattr(request.user, "organisation", None)
        if organisation is None:
            raise BusinessRuleError(
                _("La grille de criticité appartient à une organisation."), code="no_organisation"
            )
        return criticality_services.get_grid(organisation)

    @extend_schema(responses=CriticalityGridSerializer)
    def get(self, request):
        return Response(CriticalityGridSerializer(self._grid(request)).data)

    @extend_schema(request=CriticalityGridInputSerializer, responses=CriticalityGridSerializer)
    def put(self, request):
        payload = CriticalityGridInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        grid = criticality_services.update_grid(
            self._grid(request), user=request.user, **payload.validated_data
        )
        return Response(CriticalityGridSerializer(grid).data)


class CriticalityAssessmentSerializer(serializers.ModelSerializer):
    assessed_by = AuditActorSerializer(allow_null=True, read_only=True)
    scores = serializers.DictField(child=serializers.IntegerField())

    class Meta:
        model = CriticalityAssessment
        fields = [
            "id",
            "scores",
            "weighted_score",
            "result",
            "assessed_by",
            "assessed_at",
            "comment",
        ]
        read_only_fields = ["id", "weighted_score", "result", "assessed_by", "assessed_at"]
