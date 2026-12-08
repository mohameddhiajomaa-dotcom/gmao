"""Risques d'approvisionnement (règle 11, lot 11.3, E42)."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.rbac import site_access
from apps.purchasing.selectors import supply_risks

VIEW = "purchasing.view_supplieritem"


class RiskRowSerializer(serializers.Serializer):
    item = serializers.UUIDField()
    item_code = serializers.CharField()
    item_name = serializers.CharField()
    criticality = serializers.CharField()
    is_strategic = serializers.BooleanField()
    supplier = serializers.UUIDField(required=False)
    supplier_name = serializers.CharField(required=False)
    is_import = serializers.BooleanField(required=False)
    lead_time_days = serializers.IntegerField(required=False)
    suppliers = serializers.IntegerField(required=False)


class SupplyRisksSerializer(serializers.Serializer):
    single_source = RiskRowSerializer(many=True)
    no_approved_supplier = RiskRowSerializer(many=True)
    long_lead_time = RiskRowSerializer(many=True)


class SupplyRisksView(APIView):
    """Pièces vitales à source unique, sans fournisseur agréé ; délais longs (> 60 jours)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=SupplyRisksSerializer)
    def get(self, request):
        access = site_access(request.user, VIEW)
        if access.is_empty:
            raise PermissionDenied()
        site_ids = None if access.all_sites else access.site_ids
        result = supply_risks(request.user.organisation, site_ids=site_ids)
        return Response(SupplyRisksSerializer(result).data)
