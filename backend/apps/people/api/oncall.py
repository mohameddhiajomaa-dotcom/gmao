"""API des astreintes (lot 13.2) : planning tournant, génération, personne d'astreinte en cours."""

import django_filters
from django.http import Http404
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.api.base import SiteScopedViewSet
from apps.core.models import Site
from apps.core.rbac import accessible_sites, has_site_perm, writable_sites
from apps.people.models import Employee, OnCallShift, Team
from apps.people.services import oncall as services

VIEW = "people.view_oncallshift"
ADD = "people.add_oncallshift"


class OnCallShiftSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    team_name = serializers.CharField(source="team.name", read_only=True, allow_null=True)
    phone = serializers.CharField(read_only=True)
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = OnCallShift
        fields = [
            "id",
            "site",
            "site_code",
            "employee",
            "employee_name",
            "team",
            "team_name",
            "starts_at",
            "ends_at",
            "contact_phone",
            "phone",
            "is_current",
        ]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        organisation_id = getattr(user, "organisation_id", None)
        fields["employee"].queryset = Employee.objects.filter(organisation_id=organisation_id)
        fields["team"].queryset = Team.objects.filter(site__organisation_id=organisation_id)
        if isinstance(self.instance, OnCallShift):
            fields["site"].read_only = True
        return fields

    def get_is_current(self, shift: OnCallShift) -> bool:
        now = timezone.now()
        return shift.starts_at <= now < shift.ends_at


class OnCallFilter(django_filters.FilterSet):
    start = django_filters.DateFilter(field_name="ends_at", lookup_expr="date__gte")
    end = django_filters.DateFilter(field_name="starts_at", lookup_expr="date__lte")

    class Meta:
        model = OnCallShift
        fields = ["site", "employee", "team"]

    def __init__(self, data=None, *args, **kwargs):
        if data is not None:  # `from` et `to` sont des mots réservés en Python
            data = data.copy()
            for key, alias in (("from", "start"), ("to", "end")):
                if key in data and alias not in data:
                    data[alias] = data[key]
        super().__init__(data, *args, **kwargs)


class OnCallGenerateSerializer(serializers.Serializer):
    site = serializers.PrimaryKeyRelatedField(queryset=Site.objects.all())
    employees = serializers.ListField(child=serializers.UUIDField(), min_length=1)
    start = serializers.DateField()
    days = serializers.IntegerField(min_value=1, max_value=31, default=7)
    turns = serializers.IntegerField(min_value=1, max_value=104)


class OnCallCurrentSerializer(serializers.Serializer):
    site = serializers.UUIDField()
    site_code = serializers.CharField()
    site_name = serializers.CharField()
    shift = OnCallShiftSerializer(allow_null=True)


class OnCallShiftViewSet(SiteScopedViewSet):
    """Planning d'astreinte d'un site (SPEC 9.2) : une personne d'astreinte à la fois."""

    queryset = OnCallShift.objects.select_related("site", "employee", "team")
    serializer_class = OnCallShiftSerializer
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": ADD,
        "update": "people.change_oncallshift",
        "partial_update": "people.change_oncallshift",
        "destroy": "people.delete_oncallshift",
        "generate": ADD,
        "current": VIEW,
    }
    filterset_class = OnCallFilter
    ordering = ["starts_at"]

    def perform_create(self, serializer):
        serializer.instance = services.save_on_call(
            OnCallShift(**serializer.validated_data), actor=self.request.user
        )

    def perform_update(self, serializer):
        shift = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(shift, field, value)
        services.save_on_call(shift, actor=self.request.user)

    def perform_destroy(self, instance):
        services.delete_on_call(instance, actor=self.request.user)

    @extend_schema(request=OnCallGenerateSerializer, responses=OnCallShiftSerializer(many=True))
    @action(detail=False, methods=["post"])
    def generate(self, request):
        """Planning tournant : un tour par personne, dans l'ordre donné, à partir de 8 h."""
        payload = OnCallGenerateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        site = payload.validated_data["site"]
        if site not in writable_sites(request.user, ADD):
            raise PermissionDenied(_("Vous n'avez pas les droits nécessaires pour cette action."))
        ids = payload.validated_data["employees"]
        found = {
            person.pk: person
            for person in Employee.objects.filter(organisation_id=site.organisation_id, pk__in=ids)
        }
        missing = [str(pk) for pk in ids if pk not in found]
        if missing:
            raise serializers.ValidationError({"employees": [_("Personne inconnue.")]})
        shifts = services.generate(
            site,
            employees=[found[pk] for pk in ids],
            start=payload.validated_data["start"],
            days=payload.validated_data["days"],
            turns=payload.validated_data["turns"],
            actor=request.user,
        )
        data = OnCallShiftSerializer(shifts, many=True, context=self.get_serializer_context())
        return Response(data.data, status=status.HTTP_201_CREATED)

    @extend_schema(
        parameters=[OpenApiParameter("site", OpenApiTypes.UUID, description="Un seul site")],
        responses=OnCallCurrentSerializer(many=True),
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def current(self, request):
        """Personne d'astreinte en cours sur chaque site accessible (ou sur `site`)."""
        sites = [
            site
            for site in accessible_sites(request.user)
            if has_site_perm(request.user, VIEW, site.pk)
        ]
        wanted = request.query_params.get("site")
        if wanted:
            sites = [site for site in sites if str(site.pk) == wanted]
            if not sites:
                raise Http404
        context = self.get_serializer_context()
        rows = []
        for site in sites:
            shift = services.current(site)
            rows.append(
                {
                    "site": site.pk,
                    "site_code": site.code,
                    "site_name": site.name,
                    "shift": OnCallShiftSerializer(shift, context=context).data if shift else None,
                }
            )
        return Response(rows)
