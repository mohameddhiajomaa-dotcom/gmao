"""API des feuilles de temps (lot 24.2, SPEC 9.10, E79).

Lecture : la sienne (`fill_own_timesheet`), celles de son équipe (`view_team_timesheet`), celles des
sites (`view_timesheet`). Aucune donnée de coût n'est renvoyée."""

from datetime import date

from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.rbac import has_perm_somewhere, has_site_perm, site_access
from apps.people.models import Employee
from apps.work.models import Timesheet, TimesheetLine, TimesheetLineKind, TimesheetStatus
from apps.work.permissions import employee_of
from apps.work.services import timesheets as services

LID = OpenApiParameter("lid", OpenApiTypes.UUID, OpenApiParameter.PATH)


class TimesheetSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    employee_number = serializers.CharField(source="employee.employee_number", read_only=True)
    team_name = serializers.CharField(source="employee.team.name", read_only=True, allow_null=True)
    validated_by_name = serializers.CharField(
        source="validated_by.full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = Timesheet
        fields = [
            "id",
            "employee",
            "employee_name",
            "employee_number",
            "team_name",
            "week_start",
            "status",
            "total_hours",
            "overtime_hours",
            "submitted_at",
            "validated_by_name",
            "validated_at",
            "comment",
        ]
        read_only_fields = fields


class WeekEntrySerializer(serializers.Serializer):
    work_order = serializers.UUIDField()
    code = serializers.CharField()
    title = serializers.CharField()
    hours = serializers.DecimalField(max_digits=6, decimal_places=2)


class WeekOtherSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=TimesheetLineKind.choices)
    hours = serializers.DecimalField(max_digits=5, decimal_places=2)
    comment = serializers.CharField(allow_blank=True)


class WeekDaySerializer(serializers.Serializer):
    day = serializers.DateField()
    entries = WeekEntrySerializer(many=True)
    other = WeekOtherSerializer(many=True)
    total = serializers.DecimalField(max_digits=6, decimal_places=2)
    capacity = serializers.DecimalField(max_digits=6, decimal_places=2)
    excess = serializers.DecimalField(max_digits=6, decimal_places=2)


class WeekSerializer(serializers.Serializer):
    week_start = serializers.DateField()
    days = WeekDaySerializer(many=True)
    wo_hours = serializers.DecimalField(max_digits=7, decimal_places=2)
    other_hours = serializers.DecimalField(max_digits=7, decimal_places=2)
    total = serializers.DecimalField(max_digits=7, decimal_places=2)
    capacity = serializers.DecimalField(max_digits=7, decimal_places=2)
    has_calendar = serializers.BooleanField()
    excess = serializers.DecimalField(max_digits=7, decimal_places=2)
    approved_overtime = serializers.DecimalField(max_digits=7, decimal_places=2)
    uncovered = serializers.DecimalField(max_digits=7, decimal_places=2)
    running_timer = serializers.BooleanField()


class WeekViewSerializer(serializers.Serializer):
    employee = serializers.UUIDField()
    employee_name = serializers.CharField()
    timesheet = TimesheetSerializer(allow_null=True)
    week = WeekSerializer()
    can_fill = serializers.BooleanField()
    can_validate = serializers.BooleanField()
    can_reopen = serializers.BooleanField()


class TimesheetOpenSerializer(serializers.Serializer):
    week = serializers.DateField()


class LineSerializer(serializers.Serializer):
    day = serializers.DateField()
    kind = serializers.ChoiceField(choices=TimesheetLineKind.choices)
    hours = serializers.DecimalField(max_digits=5, decimal_places=2)
    comment = serializers.CharField(required=False, allow_blank=True, max_length=200)


class LineResultSerializer(LineSerializer):
    id = serializers.UUIDField()


class TimesheetRejectSerializer(serializers.Serializer):
    comment = serializers.CharField(allow_blank=True)


def readable(user):
    """Feuilles lisibles par `user` (cf. `services.can_read`)."""
    rows = Timesheet.objects.filter(employee__organisation_id=user.organisation_id)
    access = site_access(user, services.VIEW)
    if access.all_sites:
        return rows
    visible = Q(employee__site_id__in=access.site_ids)
    if has_perm_somewhere(user, services.VIEW_TEAM):
        visible |= Q(employee__team__leader__user=user, employee__team__deleted_at__isnull=True)
    if has_perm_somewhere(user, services.FILL):
        visible |= Q(employee__user=user)
    return rows.filter(visible)


def to_validate(user, rows):
    """Feuilles soumises que `user` peut décider (jamais la sienne)."""
    rows = rows.filter(status=TimesheetStatus.SUBMITTED).exclude(employee__user=user)
    access = site_access(user, services.VALIDATE)
    if access.all_sites:
        return rows
    allowed = Q(employee__site_id__in=access.site_ids)
    if has_perm_somewhere(user, services.VALIDATE_TEAM):
        allowed |= Q(employee__team__leader__user=user, employee__team__deleted_at__isnull=True)
    return rows.filter(allowed)


def can_use(user) -> bool:
    return any(
        has_perm_somewhere(user, perm)
        for perm in (services.VIEW, services.VIEW_TEAM, services.FILL)
    )


def _week_param(value: str | None, employee: Employee) -> date:
    if not value:
        return services.current_week(employee)
    try:
        day = date.fromisoformat(value)
    except ValueError as error:
        raise serializers.ValidationError({"week": ["Date attendue (AAAA-MM-JJ)."]}) from error
    return services.week_start_of(employee, day)


class TimesheetViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = TimesheetSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["employee", "status", "week_start"]
    ordering = ["-week_start", "employee__last_name"]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not can_use(request.user):
            raise PermissionDenied

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Timesheet.objects.none()
        rows = readable(self.request.user).select_related("employee__team", "validated_by")
        if self.request.query_params.get("to_validate") == "true":
            rows = to_validate(self.request.user, rows)
        return rows

    @extend_schema(
        parameters=[
            OpenApiParameter("to_validate", bool, required=False),
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def _respond(self, sheet):
        sheet = Timesheet.objects.select_related("employee__team", "validated_by").get(pk=sheet.pk)
        return Response(TimesheetSerializer(sheet).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("employee", OpenApiTypes.UUID, required=False),
            OpenApiParameter("week", OpenApiTypes.DATE, required=False),
        ],
        responses=WeekViewSerializer,
    )
    @action(detail=False, methods=["get"])
    def week(self, request):
        user = request.user
        if request.query_params.get("employee"):
            employee = get_object_or_404(
                Employee.objects.filter(organisation_id=user.organisation_id).select_related(
                    "site"
                ),
                pk=request.query_params["employee"],
            )
            if not services.can_read(user, employee):
                raise Http404
        else:
            employee = employee_of(user)
            if employee is None:
                raise Http404
        week_start = _week_param(request.query_params.get("week"), employee)
        sheet = services.sheet_for(employee, week_start)
        data = {
            "employee": employee.pk,
            "employee_name": employee.full_name,
            "timesheet": sheet,
            "week": services.week(employee, week_start),
            "can_fill": services.can_fill(user, employee),
            "can_validate": services.can_validate(user, employee),
            "can_reopen": has_site_perm(user, services.VALIDATE, employee.site_id)
            and not services.is_own(user, employee),
        }
        return Response(WeekViewSerializer(data).data)

    @extend_schema(request=TimesheetOpenSerializer, responses=TimesheetSerializer)
    @action(detail=False, methods=["post"])
    def open(self, request):
        payload = TimesheetOpenSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        employee = employee_of(request.user)
        if employee is None or not services.can_fill(request.user, employee):
            raise PermissionDenied
        week_start = services.week_start_of(employee, payload.validated_data["week"])
        return self._respond(services.sheet_for(employee, week_start, create=True))

    @extend_schema(request=LineSerializer, responses={201: LineResultSerializer})
    @action(detail=True, methods=["post"])
    def lines(self, request, pk=None):
        payload = LineSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        line = services.save_line(self.get_object(), actor=request.user, **payload.validated_data)
        return Response(
            {
                "id": line.pk,
                "day": line.day,
                "kind": line.kind,
                "hours": line.hours,
                "comment": line.comment,
            },
            status=201,
        )

    @extend_schema(request=None, responses={204: None}, parameters=[LID])
    @action(detail=True, methods=["delete"], url_path=r"lines/(?P<lid>[^/.]+)")
    def delete_line(self, request, pk=None, lid=None):
        line = get_object_or_404(TimesheetLine, pk=lid, timesheet=self.get_object())
        services.delete_line(line, actor=request.user)
        return Response(status=204)

    @extend_schema(request=None, responses=TimesheetSerializer)
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._respond(services.submit(self.get_object(), actor=request.user))

    @extend_schema(request=None, responses=TimesheetSerializer)
    @action(detail=True, methods=["post"])
    def validate(self, request, pk=None):
        return self._respond(services.validate(self.get_object(), actor=request.user))

    @extend_schema(request=TimesheetRejectSerializer, responses=TimesheetSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        payload = TimesheetRejectSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        return self._respond(
            services.reject(
                self.get_object(), actor=request.user, comment=payload.validated_data["comment"]
            )
        )

    @extend_schema(request=None, responses=TimesheetSerializer)
    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        return self._respond(services.reopen(self.get_object(), actor=request.user))
