"""API du filtre sur mesure (bloc 6.3, E62) : schéma des champs, options d'un champ et
suggestions de la recherche intelligente. Le filtre ``?where=`` lui-même est dans
`condition_filter` (chargé par les réglages DRF)."""

from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common import conditions as c
from apps.common.api.condition_filter import context_of, ensure_registered
from apps.common.api.condition_filter import to_drf as _drf
from apps.core.rbac import has_perm_somewhere

# Droit de lecture de chaque liste filtrable.
READ_PERMS = {
    "work_orders": "work.view_workorder",
    "work_requests": "work.view_workrequest",
    "assets": "assets.view_asset",
    "items": "inventory.view_item",
    "employees": "people.view_employee",
    "stock": "inventory.view_itemstock",
    "pm_plans": "preventive.view_pmplan",
}


def _schema(request, resource: str) -> c.Schema:
    ensure_registered()
    perm = READ_PERMS.get(resource)
    if perm is None:
        raise Http404
    if not has_perm_somewhere(request.user, perm):
        raise PermissionDenied
    return c.get_schema(resource)


class ConditionChoiceSerializer(serializers.Serializer):
    value = serializers.CharField()
    label = serializers.CharField()


class ConditionFieldSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    group = serializers.CharField()
    type = serializers.ChoiceField(choices=list(c.OPERATORS))
    operators = serializers.ListField(child=serializers.CharField())
    choices = ConditionChoiceSerializer(many=True, allow_null=True)
    has_options = serializers.BooleanField()
    suggest = serializers.BooleanField()


class ConditionSchemaSerializer(serializers.Serializer):
    resource = serializers.CharField()
    fields = ConditionFieldSerializer(many=True)


class ConditionOptionSerializer(serializers.Serializer):
    id = serializers.CharField()
    label = serializers.CharField()


class ConditionSuggestionSerializer(serializers.Serializer):
    field = serializers.CharField()
    field_label = serializers.CharField()
    value = serializers.CharField()
    label = serializers.CharField()


class FilterSchemaView(APIView):
    """Champs filtrables d'une liste, avec leurs conditions et leurs valeurs fixes."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=ConditionSchemaSerializer)
    def get(self, request, resource):
        schema = _schema(request, resource)
        fields = [
            {
                "key": spec.key,
                "label": str(spec.label),
                "group": str(spec.group),
                "type": spec.type,
                "operators": spec.allowed(),
                "choices": (
                    [{"value": str(code), "label": str(label)} for code, label in spec.choices]
                    if spec.choices is not None
                    else None
                ),
                "has_options": spec.options is not None,
                "suggest": spec.suggest,
            }
            for spec in schema.fields
        ]
        return Response(ConditionSchemaSerializer({"resource": resource, "fields": fields}).data)


class FilterOptionsView(APIView):
    """Valeurs d'un champ (au plus 50) ; ``ids=a,b`` relit les libellés d'une vue enregistrée."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("search", str),
            OpenApiParameter("site", str),
            OpenApiParameter("ids", str),
        ],
        responses=ConditionOptionSerializer(many=True),
    )
    def get(self, request, resource, field):
        schema = _schema(request, resource)
        try:
            spec = schema.field(field)
        except KeyError:
            raise Http404 from None
        ctx = context_of(request)
        ids = [value for value in (request.query_params.get("ids") or "").split(",") if value]
        if ids:
            try:
                valid = c._ids(ids)
            except DjangoValidationError as error:
                raise _drf(error) from None
            rows = list(spec.options(ctx, "").filter(pk__in=valid)) if spec.options else []
        else:
            rows = c.option_rows(spec, ctx, request.query_params.get("search") or "")
        data = [{"id": str(row.pk), "label": spec.label_of(row)} for row in rows]
        return Response(ConditionOptionSerializer(data, many=True).data)


class FilterSuggestView(APIView):
    """Recherche intelligente : la saisie proposée comme valeur des champs marqués `suggest`."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter("q", str), OpenApiParameter("site", str)],
        responses=ConditionSuggestionSerializer(many=True),
    )
    def get(self, request, resource):
        schema = _schema(request, resource)
        text = (request.query_params.get("q") or "").strip()
        if len(text) < 2:
            return Response([])
        ctx = context_of(request)
        result = []
        for spec in schema.fields:
            if not spec.suggest or spec.options is None:
                continue
            for row in c.option_rows(spec, ctx, text, limit=4):
                result.append(
                    {
                        "field": spec.key,
                        "field_label": str(spec.label),
                        "value": str(row.pk),
                        "label": spec.label_of(row),
                    }
                )
                if len(result) >= 8:
                    return Response(ConditionSuggestionSerializer(result, many=True).data)
        return Response(ConditionSuggestionSerializer(result, many=True).data)
