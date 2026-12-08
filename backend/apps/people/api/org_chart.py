from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.people.api.employees import CanReadEmployees, visible_employees
from apps.people.models import EmployeeStatus
from apps.people.services.org_chart import org_chart


class OrgChartNodeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    job_title_name = serializers.CharField()
    team_name = serializers.CharField()
    site_code = serializers.CharField()
    status = serializers.CharField()
    is_external = serializers.BooleanField()
    reports = serializers.ListField(child=serializers.DictField())


class OrgChartView(APIView):
    """Organigramme du personnel visible, par responsable hiérarchique."""

    permission_classes = [IsAuthenticated, CanReadEmployees]

    @extend_schema(
        parameters=[
            OpenApiParameter("site", OpenApiTypes.UUID),
            OpenApiParameter("department", OpenApiTypes.UUID),
            OpenApiParameter("include_inactive", OpenApiTypes.BOOL),
        ],
        responses=OrgChartNodeSerializer(many=True),
    )
    def get(self, request):
        rows = visible_employees(request.user)
        params = request.query_params
        if params.get("site"):
            rows = rows.filter(site_id=params["site"])
        if params.get("department"):
            rows = rows.filter(department_id=params["department"])
        if params.get("include_inactive", "").lower() not in ("true", "1"):
            rows = rows.filter(status=EmployeeStatus.ACTIVE)
        return Response(org_chart(rows))
