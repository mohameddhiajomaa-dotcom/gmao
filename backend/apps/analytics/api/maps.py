"""Carte des sites (lot 25.3, SPEC 4.2, E80) : `GET /sites/map/`."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.services import maps


class SiteMapSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, allow_null=True)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, allow_null=True)
    machines = serializers.IntegerField()
    machines_down = serializers.IntegerField()
    open_work_orders = serializers.IntegerField()
    availability = serializers.FloatField(allow_null=True)


class HeatmapZoneSerializer(serializers.Serializer):
    zone = serializers.UUIDField()
    name = serializers.CharField()
    machines = serializers.IntegerField()
    value = serializers.DecimalField(max_digits=16, decimal_places=3)
    intensity = serializers.DecimalField(max_digits=5, decimal_places=3)


class HeatmapSerializer(serializers.Serializer):
    metric = serializers.ChoiceField(choices=["failures", "costs"])
    labor_included = serializers.BooleanField()
    zones = HeatmapZoneSerializer(many=True)

    def get_fields(self):
        fields = super().get_fields()
        fields["from"] = serializers.DateField()
        fields["to"] = serializers.DateField()
        return fields


class SitesMapView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=SiteMapSerializer(many=True))
    def get(self, request):
        return Response(SiteMapSerializer(maps.sites_map(request.user), many=True).data)
