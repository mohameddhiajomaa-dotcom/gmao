from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.base import scope_queryset
from apps.core.models import Company, Site, User
from apps.core.services import search


class SearchResultSerializer(serializers.Serializer):
    type = serializers.CharField()
    type_label = serializers.CharField()
    id = serializers.CharField()
    code = serializers.CharField(allow_blank=True)
    label = serializers.CharField()
    sublabel = serializers.CharField(allow_blank=True)
    link = serializers.CharField()


class SearchView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("q", str, OpenApiParameter.QUERY, required=True),
            OpenApiParameter("types", str, OpenApiParameter.QUERY, description="sites,companies"),
        ],
        responses=SearchResultSerializer(many=True),
    )
    def get(self, request):
        types = {t for t in request.query_params.get("types", "").split(",") if t} or None
        return Response(search.run(request.user, request.query_params.get("q", ""), types=types))


def _organisation_filter(qs, user, lookup="organisation_id"):
    if user.is_superuser and user.organisation_id is None:
        return qs
    return qs.filter(**{lookup: user.organisation_id})


def register_core_providers() -> None:
    search.register(
        search.SearchProvider(
            type="sites",
            label=_("Sites"),
            permission="core.view_site",
            queryset=lambda user: scope_queryset(
                Site.objects.all(),
                user,
                "core.view_site",
                site_id_lookup="id",
                organisation_lookup="organisation",
            ),
            fields=("name", "code"),
            to_result=lambda site: {
                "id": str(site.id),
                "code": site.code,
                "label": site.name,
                "sublabel": site.get_site_type_display(),
                "link": "/administration/sites",
            },
        )
    )
    search.register(
        search.SearchProvider(
            type="companies",
            label=_("Tiers"),
            permission="core.view_company",
            queryset=lambda user: _organisation_filter(Company.objects.all(), user),
            fields=("name", "code", "tax_id"),
            to_result=lambda company: {
                "id": str(company.id),
                "code": company.code,
                "label": company.name,
                "sublabel": company.get_status_display(),
                "link": f"/companies/{company.id}",
            },
        )
    )
    search.register(
        search.SearchProvider(
            type="users",
            label=_("Utilisateurs"),
            permission="core.view_user",
            queryset=lambda user: _organisation_filter(User.objects.all(), user),
            fields=("last_name", "first_name", "email"),
            to_result=lambda person: {
                "id": str(person.id),
                "code": "",
                "label": person.full_name,
                "sublabel": person.email,
                "link": "/administration/users",
            },
        )
    )
