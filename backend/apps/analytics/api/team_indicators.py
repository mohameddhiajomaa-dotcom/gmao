"""API des indicateurs d'équipe et individuels (lot 24.2, SPEC 9.10, E79).

Équipes : droit `work.view_team_indicators` sur le site (responsable, méthodes, Direction) ; le
chef d'équipe sans ce droit voit les équipes qu'il dirige. Individuels : responsable seulement
(`work.view_individual_indicators`, exclu du « tout lire » de la Direction)."""

from datetime import date, timedelta

from django.http import Http404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.team_indicators import individual_indicators, team_indicators
from apps.core.models import Site
from apps.core.rbac import has_perm_somewhere, has_site_perm
from apps.people.api.access import visible_employees
from apps.people.models import Team

TEAM_PERM = "work.view_team_indicators"
INDIVIDUAL_PERM = "work.view_individual_indicators"
PERIOD = [
    OpenApiParameter("from", OpenApiTypes.DATE, required=False),
    OpenApiParameter("to", OpenApiTypes.DATE, required=False),
]


def _period(params) -> tuple[date, date]:
    try:
        end = date.fromisoformat(params["to"]) if params.get("to") else timezone.localdate()
        start = date.fromisoformat(params["from"]) if params.get("from") else end - timedelta(29)
    except ValueError as error:
        raise serializers.ValidationError({"from": ["Date attendue (AAAA-MM-JJ)."]}) from error
    if start > end or (end - start).days > 366:
        raise serializers.ValidationError({"from": ["Période de 1 à 366 jours."]})
    return start, end


class MeasuresSerializer(serializers.Serializer):
    capacity_hours = serializers.DecimalField(max_digits=9, decimal_places=2)
    wo_hours = serializers.DecimalField(max_digits=9, decimal_places=2)
    preventive_hours = serializers.DecimalField(max_digits=9, decimal_places=2)
    corrective_hours = serializers.DecimalField(max_digits=9, decimal_places=2)
    preventive_share = serializers.DecimalField(max_digits=6, decimal_places=3, allow_null=True)
    corrective_share = serializers.DecimalField(max_digits=6, decimal_places=3, allow_null=True)
    occupancy = serializers.DecimalField(max_digits=6, decimal_places=3, allow_null=True)
    planned_hours = serializers.DecimalField(max_digits=9, decimal_places=2)
    actual_hours = serializers.DecimalField(max_digits=9, decimal_places=2)
    actual_vs_planned = serializers.DecimalField(max_digits=6, decimal_places=3, allow_null=True)


class TeamMeasuresSerializer(MeasuresSerializer):
    team = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    members = serializers.IntegerField()


class TeamIndicatorsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter("site", OpenApiTypes.UUID, required=True), *PERIOD],
        responses=TeamMeasuresSerializer(many=True),
    )
    def get(self, request):
        user = request.user
        site = Site.objects.filter(
            organisation_id=user.organisation_id, pk=request.query_params.get("site")
        ).first()
        if site is None:
            raise serializers.ValidationError({"site": ["Site inconnu."]})
        start, end = _period(request.query_params)
        if has_site_perm(user, TEAM_PERM, site.pk):
            teams = None
        elif has_perm_somewhere(user, "work.view_team_timesheet"):
            teams = Team.objects.filter(site=site, leader__user=user)
        else:
            raise PermissionDenied
        rows = team_indicators(user, site_id=site.pk, start=start, end=end, teams=teams)
        return Response(TeamMeasuresSerializer(rows, many=True).data)


class EmployeeIndicatorsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(parameters=PERIOD, responses=MeasuresSerializer)
    def get(self, request, pk):
        employee = visible_employees(request.user).select_related("site").filter(pk=pk).first()
        if employee is None:
            raise Http404
        if not has_site_perm(request.user, INDIVIDUAL_PERM, employee.site_id):
            raise PermissionDenied
        start, end = _period(request.query_params)
        return Response(
            MeasuresSerializer(individual_indicators(employee, start=start, end=end)).data
        )
