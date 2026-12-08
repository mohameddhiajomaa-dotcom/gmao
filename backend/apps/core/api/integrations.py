"""Clés d'API (lot 24.3, E79) : Administration › Clés d'API, par un administrateur de toute
l'organisation ; la clé n'est renvoyée qu'à la création."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.api.base import OrganisationScopedViewSet
from apps.core.models import IntegrationClient, IntegrationScope
from apps.core.services import integrations


class IntegrationClientSerializer(serializers.ModelSerializer):
    scopes = serializers.ListField(
        child=serializers.ChoiceField(choices=IntegrationScope.choices), allow_empty=True
    )
    created_by_name = serializers.CharField(
        source="created_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = IntegrationClient
        fields = [
            "id",
            "name",
            "key_prefix",
            "scopes",
            "last_used_at",
            "is_active",
            "revoked_at",
            "created_at",
            "created_by_name",
        ]
        read_only_fields = [
            "id",
            "key_prefix",
            "last_used_at",
            "is_active",
            "revoked_at",
            "created_at",
        ]


class CreatedClientSerializer(IntegrationClientSerializer):
    key = serializers.CharField(read_only=True)

    class Meta(IntegrationClientSerializer.Meta):
        fields = [*IntegrationClientSerializer.Meta.fields, "key"]


class IntegrationClientViewSet(OrganisationScopedViewSet):
    queryset = IntegrationClient.objects.select_related("created_by")
    serializer_class = IntegrationClientSerializer
    http_method_names = ["get", "post", "head", "options"]
    permission_map = {
        "list": "core.view_integrationclient",
        "retrieve": "core.view_integrationclient",
        "create": "core.add_integrationclient",
        "revoke": "core.change_integrationclient",
    }

    @extend_schema(request=IntegrationClientSerializer, responses={201: CreatedClientSerializer})
    def create(self, request, *args, **kwargs):
        payload = IntegrationClientSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        client, key = integrations.create_client(
            request.user.organisation,
            name=payload.validated_data["name"],
            scopes=payload.validated_data["scopes"],
            actor=request.user,
        )
        data = IntegrationClientSerializer(client).data
        return Response({**data, "key": key}, status=201)

    @extend_schema(request=None, responses=IntegrationClientSerializer)
    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        client = integrations.revoke(self.get_object(), actor=request.user)
        return Response(IntegrationClientSerializer(client).data)
