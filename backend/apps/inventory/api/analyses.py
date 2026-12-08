"""Analyses de stock (lot 25.1, SPEC 10.7, E80) : `GET /stock-analyses/?site=&months=`."""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import Site
from apps.core.rbac import site_access
from apps.inventory.services import analyses

READ = "inventory.view_stockmovement"
MONEY = {"max_digits": 16, "decimal_places": 3}
QTY = {"max_digits": 16, "decimal_places": 3}


class RotationSerializer(serializers.Serializer):
    issued_value = serializers.DecimalField(**MONEY)
    average_value = serializers.DecimalField(**MONEY)
    rate = serializers.DecimalField(max_digits=8, decimal_places=2, allow_null=True)


class ServiceByCriticalitySerializer(serializers.Serializer):
    criticality = serializers.CharField()
    served = serializers.IntegerField()
    stockouts = serializers.IntegerField()
    rate = serializers.DecimalField(max_digits=6, decimal_places=3, allow_null=True)
    target = serializers.DecimalField(max_digits=6, decimal_places=3)


class ServiceSerializer(serializers.Serializer):
    served = serializers.IntegerField()
    stockouts = serializers.IntegerField()
    requested = serializers.IntegerField()
    rate = serializers.DecimalField(max_digits=6, decimal_places=3, allow_null=True)
    by_criticality = ServiceByCriticalitySerializer(many=True)


class StockoutRowSerializer(serializers.Serializer):
    item = serializers.UUIDField()
    item_code = serializers.CharField()
    item_name = serializers.CharField()
    criticality = serializers.CharField()
    warehouse_code = serializers.CharField()
    work_order = serializers.UUIDField(allow_null=True)
    work_order_code = serializers.CharField(allow_blank=True)
    requested_qty = serializers.DecimalField(**QTY)
    available_qty = serializers.DecimalField(**QTY)
    occurred_at = serializers.DateTimeField()
    served_later = serializers.BooleanField()


class AbcCellSerializer(serializers.Serializer):
    importance = serializers.CharField()
    criticality = serializers.CharField()
    items = serializers.IntegerField()
    value = serializers.DecimalField(**MONEY)


class DormantRowSerializer(serializers.Serializer):
    item = serializers.UUIDField()
    item_code = serializers.CharField()
    item_name = serializers.CharField()
    criticality = serializers.CharField()
    qty = serializers.DecimalField(**QTY)
    value = serializers.DecimalField(**MONEY)
    last_issue_at = serializers.DateTimeField(allow_null=True)


class ObsoleteRowSerializer(serializers.Serializer):
    item = serializers.UUIDField()
    item_code = serializers.CharField()
    item_name = serializers.CharField()
    reason = serializers.CharField(allow_blank=True)
    qty = serializers.DecimalField(**QTY)
    value = serializers.DecimalField(**MONEY)


class StockAnalysesSerializer(serializers.Serializer):
    value = serializers.DecimalField(**MONEY)
    rotation = RotationSerializer()
    service = ServiceSerializer()
    stockouts = StockoutRowSerializer(many=True)
    abc = AbcCellSerializer(many=True)
    dormant = DormantRowSerializer(many=True)
    obsolete = ObsoleteRowSerializer(many=True)


def readable_site_ids(user, site=None) -> list:
    access = site_access(user, READ)
    sites = Site.objects.filter(organisation_id=user.organisation_id)
    if not access.all_sites:
        sites = sites.filter(pk__in=access.site_ids)
    if site:
        sites = sites.filter(pk=site)
    ids = list(sites.values_list("pk", flat=True))
    if not ids:
        raise PermissionDenied
    return ids


class StockAnalysesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("site", OpenApiTypes.UUID, required=False),
            OpenApiParameter("months", int, required=False, enum=[6, 12, 24]),
        ],
        responses=StockAnalysesSerializer,
    )
    def get(self, request):
        site_ids = readable_site_ids(request.user, request.query_params.get("site"))
        try:
            months = int(request.query_params.get("months", 12))
        except ValueError:
            months = 12
        if months not in (6, 12, 24):
            raise serializers.ValidationError({"months": ["6, 12 ou 24 mois."]})
        return Response(StockAnalysesSerializer(analyses.analyses(site_ids, months=months)).data)
