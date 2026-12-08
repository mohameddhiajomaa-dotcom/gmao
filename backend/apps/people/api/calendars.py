"""API des postes, calendriers de travail, affectations et jours fériés (lot 13.1)."""

from datetime import date, timedelta

import django_filters
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.core.api.base import OrganisationScopedViewSet, SiteScopedViewSet
from apps.core.models import Organisation, Site
from apps.core.rbac import writable_sites
from apps.people.models import (
    OFF,
    CalendarAssignment,
    Employee,
    Holiday,
    ShiftType,
    Team,
    WorkCalendar,
)
from apps.people.services import calendars as services
from apps.people.services.availability import PERIOD_MAX_DAYS, code_for

PERIOD_PARAMETERS = [
    OpenApiParameter(
        "from", OpenApiTypes.DATE, description="Premier jour (défaut : début du mois)"
    ),
    OpenApiParameter("to", OpenApiTypes.DATE, description="Dernier jour (défaut : fin du mois)"),
]


def period(request) -> tuple[date, date]:
    """Période `from`–`to` (bornes incluses) ; le mois en cours par défaut ; 62 jours au plus."""
    today = timezone.localdate()
    first = today.replace(day=1)
    last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    raw_from = request.query_params.get("from")
    raw_to = request.query_params.get("to")
    start = parse_date(raw_from) if raw_from else first
    end = parse_date(raw_to) if raw_to else last
    if start is None:
        raise ValidationError({"from": [_("Date invalide.")]})
    if end is None:
        raise ValidationError({"to": [_("Date invalide.")]})
    if end < start:
        raise ValidationError({"to": [_("La fin précède le début.")]})
    if (end - start).days + 1 > PERIOD_MAX_DAYS:
        raise ValidationError(
            {"to": [_("Période de %(days)s jours au plus.") % {"days": PERIOD_MAX_DAYS}]}
        )
    return start, end


def _permissions(model: str) -> dict[str, str]:
    view = f"people.view_{model}"
    change = f"people.change_{model}"
    return {
        "list": view,
        "retrieve": view,
        "create": f"people.add_{model}",
        "update": change,
        "partial_update": change,
        "destroy": f"people.delete_{model}",
    }


class ShiftTypeSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)

    class Meta:
        model = ShiftType
        fields = [
            "id",
            "site",
            "site_code",
            "code",
            "label",
            "start_time",
            "end_time",
            "paid_hours",
        ]
        read_only_fields = ["id"]
        validators = []  # unicité contrôlée par le service

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, ShiftType):
            fields["site"].read_only = True
        return fields


class ShiftTypeViewSet(SiteScopedViewSet):
    """Postes d'un site : journée, matin, après-midi, nuit."""

    queryset = ShiftType.objects.select_related("site")
    serializer_class = ShiftTypeSerializer
    permission_map = _permissions("shifttype")
    filterset_fields = ["site"]
    ordering = ["site__code", "start_time", "code"]

    def perform_create(self, serializer):
        serializer.instance = services.save_shift_type(
            ShiftType(**serializer.validated_data), actor=self.request.user
        )

    def perform_update(self, serializer):
        shift = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(shift, field, value)
        services.save_shift_type(shift, actor=self.request.user)

    def perform_destroy(self, instance):
        services.delete_shift_type(instance, actor=self.request.user)


class WorkCalendarSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True)
    pattern = serializers.ListField(child=serializers.CharField(max_length=10))

    class Meta:
        model = WorkCalendar
        fields = ["id", "site", "site_code", "name", "regime", "cycle_days", "pattern"]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, WorkCalendar):
            fields["site"].read_only = True
        return fields


PreviewSerializer = inline_serializer(
    "WorkCalendarPreview",
    fields={
        "days": serializers.ListField(child=serializers.DateField()),
        "rows": serializers.ListField(
            child=inline_serializer(
                "WorkCalendarPreviewRow",
                fields={
                    "target": serializers.ChoiceField(choices=["team", "employee"]),
                    "id": serializers.UUIDField(),
                    "name": serializers.CharField(),
                    "codes": serializers.ListField(child=serializers.CharField()),
                },
            )
        ),
    },
)


class WorkCalendarViewSet(SiteScopedViewSet):
    """Calendriers de travail (journée, 2×8, 3×8, cycle libre) et leur vue du mois."""

    queryset = WorkCalendar.objects.select_related("site")
    serializer_class = WorkCalendarSerializer
    permission_map = {**_permissions("workcalendar"), "preview": "people.view_workcalendar"}
    filterset_fields = ["site", "regime"]
    search_fields = ["name"]
    ordering = ["site__code", "name"]

    def perform_create(self, serializer):
        serializer.instance = services.save_calendar(
            WorkCalendar(**serializer.validated_data), actor=self.request.user
        )

    def perform_update(self, serializer):
        calendar = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(calendar, field, value)
        services.save_calendar(calendar, actor=self.request.user)

    def perform_destroy(self, instance):
        services.delete_calendar(instance, actor=self.request.user)

    @extend_schema(parameters=PERIOD_PARAMETERS, responses=PreviewSerializer)
    @action(detail=True, methods=["get"])
    def preview(self, request, pk=None):
        """Poste de chaque équipe ou personne affectée, jour par jour (fériés : `HOLIDAY`)."""
        calendar = self.get_object()
        start, end = period(request)
        days = [start + timedelta(days=offset) for offset in range((end - start).days + 1)]
        holidays = set(
            Holiday.objects.filter(
                organisation_id=calendar.site.organisation_id,
                country=calendar.site.country,
                day__range=(start, end),
            )
            .filter(Q(site__isnull=True) | Q(site_id=calendar.site_id))
            .values_list("day", flat=True)
        )
        assignments = (
            calendar.assignments.filter(valid_from__lte=end)
            .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=start))
            .select_related("team", "employee", "work_calendar")
            .order_by("team__code", "employee__last_name", "valid_from")
        )
        rows = []
        for assignment in assignments:
            codes = []
            for day in days:
                if not assignment.covers(day):
                    codes.append("")
                elif day in holidays:
                    codes.append("HOLIDAY")
                else:
                    codes.append(code_for(assignment, day) or OFF)
            target = assignment.team or assignment.employee
            rows.append(
                {
                    "target": "team" if assignment.team_id else "employee",
                    "id": str(target.pk),
                    "name": target.name if assignment.team_id else target.full_name,
                    "codes": codes,
                }
            )
        return Response({"days": [day.isoformat() for day in days], "rows": rows})


class CalendarAssignmentSerializer(serializers.ModelSerializer):
    work_calendar_name = serializers.CharField(source="work_calendar.name", read_only=True)
    site = serializers.UUIDField(source="work_calendar.site_id", read_only=True)
    team_name = serializers.CharField(source="team.name", read_only=True, allow_null=True)
    employee_name = serializers.CharField(
        source="employee.full_name", read_only=True, allow_null=True
    )
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = CalendarAssignment
        fields = [
            "id",
            "work_calendar",
            "work_calendar_name",
            "site",
            "team",
            "team_name",
            "employee",
            "employee_name",
            "cycle_start",
            "valid_from",
            "valid_to",
            "is_current",
        ]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            for name in ("work_calendar", "team", "employee"):
                fields[name].queryset = fields[name].queryset.none()
            return fields
        view = self.context.get("view")
        perm = view.get_required_permission() if view is not None else None
        sites = writable_sites(user, perm) if perm else Site.objects.none()
        fields["work_calendar"].queryset = WorkCalendar.objects.filter(site__in=sites)
        fields["team"].queryset = Team.objects.filter(site__in=sites)
        fields["employee"].queryset = Employee.objects.filter(site__in=sites)
        if isinstance(self.instance, CalendarAssignment):
            for name in ("work_calendar", "team", "employee", "valid_from"):
                fields[name].read_only = True
        return fields

    def get_is_current(self, assignment: CalendarAssignment) -> bool:
        return assignment.covers(timezone.localdate())


class CalendarAssignmentViewSet(SiteScopedViewSet):
    """Calendrier d'une équipe ou d'une personne sur une période (rotation : `cycle_start`)."""

    queryset = CalendarAssignment.objects.select_related("work_calendar", "team", "employee")
    serializer_class = CalendarAssignmentSerializer
    permission_map = _permissions("calendarassignment")
    site_id_lookup = "work_calendar__site_id"
    organisation_lookup = "work_calendar__site__organisation"
    filterset_fields = ["work_calendar", "team", "employee"]
    ordering = ["-valid_from"]

    def perform_create(self, serializer):
        serializer.instance = services.save_calendar_assignment(
            CalendarAssignment(**serializer.validated_data), actor=self.request.user
        )

    def perform_update(self, serializer):
        assignment = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(assignment, field, value)
        services.save_calendar_assignment(assignment, actor=self.request.user)

    def perform_destroy(self, instance):
        services.delete_calendar_assignment(instance, actor=self.request.user)


class HolidaySerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True, allow_null=True)

    class Meta:
        model = Holiday
        fields = ["id", "country", "site", "site_code", "day", "name"]
        read_only_fields = ["id"]
        validators = []  # doublons contrôlés par le service

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        organisation_id = getattr(user, "organisation_id", None)
        fields["site"].queryset = Site.objects.filter(organisation_id=organisation_id)
        return fields


class HolidayFilter(django_filters.FilterSet):
    year = django_filters.NumberFilter(field_name="day__year")

    class Meta:
        model = Holiday
        fields = ["country", "site", "year"]


class FixedHolidaysSerializer(serializers.Serializer):
    country = serializers.CharField(max_length=2)

    def validate_country(self, value: str) -> str:
        value = value.upper()
        if value not in services.FIXED_HOLIDAYS:
            raise serializers.ValidationError(_("Aucune fête fixe connue pour ce pays."))
        return value

    year = serializers.IntegerField(min_value=2000, max_value=2100)


class HolidayViewSet(OrganisationScopedViewSet):
    """Jours fériés par pays, éventuellement propres à un site (référentiel de l'organisation)."""

    queryset = Holiday.objects.select_related("site")
    serializer_class = HolidaySerializer
    permission_map = {**_permissions("holiday"), "fixed": "people.add_holiday"}
    filterset_class = HolidayFilter
    ordering = ["day", "name"]

    def _organisation(self) -> Organisation:
        return Organisation.objects.get(pk=self.get_organisation_id())

    def perform_create(self, serializer):
        serializer.instance = services.save_holiday(
            Holiday(organisation=self._organisation(), **serializer.validated_data),
            actor=self.request.user,
        )

    def perform_update(self, serializer):
        holiday = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(holiday, field, value)
        services.save_holiday(holiday, actor=self.request.user)

    def perform_destroy(self, instance):
        services.delete_holiday(instance, actor=self.request.user)

    @extend_schema(request=FixedHolidaysSerializer, responses=HolidaySerializer(many=True))
    @action(detail=False, methods=["post"])
    def fixed(self, request):
        """Pré-remplit les fêtes à date fixe d'une année (idempotent)."""
        payload = FixedHolidaysSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        rows = services.fixed_holidays(
            self._organisation(), actor=request.user, **payload.validated_data
        )
        return Response(
            HolidaySerializer(rows, many=True, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )
