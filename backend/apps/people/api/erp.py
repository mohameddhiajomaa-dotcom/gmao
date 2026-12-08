"""Réception des coûts horaires de l'ERP (lot 24.3, E79) : `PUT /integrations/erp/labor-rates/`.

Authentification par clé d'API (portée `erp.labor_rates`) ; l'organisation vient de la clé ;
débit limité (`integration`)."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.integration_auth import HasIntegrationScope, IntegrationKeyAuthentication
from apps.core.models import IntegrationScope
from apps.people.services import erp


class ErpLaborRateSerializer(serializers.Serializer):
    trade = serializers.CharField(max_length=20)
    category = serializers.CharField(max_length=20)
    hourly_cost = serializers.DecimalField(max_digits=10, decimal_places=3)
    valid_from = serializers.DateField()
    external_ref = serializers.CharField(max_length=50, required=False, allow_blank=True)


class ErpEmployeeRateSerializer(serializers.Serializer):
    employee = serializers.CharField(max_length=50, help_text="Référence externe ou matricule")
    hourly_cost = serializers.DecimalField(max_digits=10, decimal_places=3)
    valid_from = serializers.DateField()
    external_ref = serializers.CharField(max_length=50, required=False, allow_blank=True)


class ErpRatesSerializer(serializers.Serializer):
    labor_rates = ErpLaborRateSerializer(many=True, required=False)
    employee_rates = ErpEmployeeRateSerializer(many=True, required=False)


class ErpRatesResultSerializer(serializers.Serializer):
    created = serializers.IntegerField()
    updated = serializers.IntegerField()
    unchanged = serializers.IntegerField()


class ErpLaborRatesView(APIView):
    authentication_classes = [IntegrationKeyAuthentication]
    permission_classes = [HasIntegrationScope]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "integration"
    required_scope = IntegrationScope.ERP_LABOR_RATES

    @extend_schema(request=ErpRatesSerializer, responses=ErpRatesResultSerializer)
    def put(self, request):
        payload = ErpRatesSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        result = erp.apply_rates(
            request.auth.organisation,
            labor_rates=payload.validated_data.get("labor_rates", []),
            employee_rates=payload.validated_data.get("employee_rates", []),
        )
        return Response(result)
