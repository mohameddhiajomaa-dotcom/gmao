"""API des absences, des heures supplémentaires, de l'emploi du temps et de la capacité (lot 13.1).

Lecture : selon les droits de la fiche de la personne (`visible_employees`, lot 5.1).
Écriture : contrôlée par les services (site de la personne, ou chef de son équipe)."""

import django_filters
from django.db.models import Q
from drf_spectacular.utils import extend_schema, extend_schema_field, inline_serializer
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.people.api.access import CanReadEmployees, visible_employees
from apps.people.api.calendars import PERIOD_PARAMETERS, period
from apps.people.models import Absence, Employee, Holiday, OnCallShift, Overtime
from apps.people.services import absences as services
from apps.people.services import availability


class _EmployeeField(serializers.PrimaryKeyRelatedField):
    def get_queryset(self):
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return Employee.objects.none()
        return visible_employees(user)


ToReassignSerializer = inline_serializer(
    "AbsenceToReassign",
    fields={
        "assignment": serializers.UUIDField(),
        "work_order": serializers.UUIDField(),
        "work_order_code": serializers.CharField(),
        "scheduled_start": serializers.DateTimeField(),
        "scheduled_end": serializers.DateTimeField(),
    },
)


class AbsenceSerializer(serializers.ModelSerializer):
    employee = _EmployeeField()
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    to_reassign = serializers.SerializerMethodField()

    class Meta:
        model = Absence
        fields = [
            "id",
            "employee",
            "employee_name",
            "starts_at",
            "ends_at",
            "absence_type",
            "comment",
            "to_reassign",
        ]
        read_only_fields = ["id"]

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, Absence):
            fields["employee"].read_only = True
        return fields

    @extend_schema_field(serializers.ListField(child=ToReassignSerializer))
    def get_to_reassign(self, absence: Absence) -> list:
        """Affectations d'OT signalées par cette écriture (règle 15) ; vide en lecture."""
        return [
            {
                "assignment": str(row.pk),
                "work_order": str(row.work_order_id),
                "work_order_code": row.work_order.code,
                "scheduled_start": row.scheduled_start,
                "scheduled_end": row.scheduled_end,
            }
            for row in self.context.get("to_reassign", [])
        ]


class PeriodFilter(django_filters.FilterSet):
    """Lignes qui chevauchent `from`–`to`, filtres par personne et par équipe."""

    team = django_filters.UUIDFilter(field_name="employee__team")
    start = django_filters.DateFilter(method="filter_from", label="Depuis")
    end = django_filters.DateFilter(method="filter_to", label="Jusqu'au")

    def filter_from(self, queryset, name, value):
        return queryset.filter(ends_at__date__gte=value)

    def filter_to(self, queryset, name, value):
        return queryset.filter(starts_at__date__lte=value)

    def __init__(self, data=None, *args, **kwargs):
        if data is not None:  # `from` et `to` sont des mots réservés en Python
            data = data.copy()
            for key, alias in (("from", "start"), ("to", "end")):
                if key in data and alias not in data:
                    data[alias] = data[key]
        super().__init__(data, *args, **kwargs)


class AbsenceFilter(PeriodFilter):
    class Meta:
        model = Absence
        fields = ["employee", "absence_type"]


class OvertimeFilter(PeriodFilter):
    class Meta:
        model = Overtime
        fields = ["employee", "status"]


class _PersonalTimeViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, CanReadEmployees]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset.none()
        return self.queryset.filter(employee__in=visible_employees(self.request.user))


class AbsenceViewSet(_PersonalTimeViewSet):
    """Absences génériques (congé, formation, absence, autre), sans information médicale."""

    queryset = Absence.objects.select_related("employee")
    serializer_class = AbsenceSerializer
    filterset_class = AbsenceFilter
    ordering = ["-starts_at"]

    def _write(self, absence: Absence, code: int):
        absence, touched = services.save_absence(absence, actor=self.request.user)
        context = {**self.get_serializer_context(), "to_reassign": touched}
        return Response(AbsenceSerializer(absence, context=context).data, status=code)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._write(Absence(**serializer.validated_data), status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        absence = self.get_object()
        serializer = self.get_serializer(absence, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(absence, field, value)
        return self._write(absence, status.HTTP_200_OK)

    def perform_destroy(self, instance):
        services.delete_absence(instance, actor=self.request.user)


class OvertimeSerializer(serializers.ModelSerializer):
    employee = _EmployeeField()
    employee_name = serializers.CharField(source="employee.full_name", read_only=True)
    decided_by_name = serializers.CharField(
        source="decided_by.get_full_name", read_only=True, allow_null=True
    )

    class Meta:
        model = Overtime
        fields = [
            "id",
            "employee",
            "employee_name",
            "starts_at",
            "ends_at",
            "reason",
            "status",
            "decided_by_name",
            "decided_at",
        ]
        read_only_fields = ["id", "status", "decided_at"]

    def get_fields(self):
        fields = super().get_fields()
        if isinstance(self.instance, Overtime):
            fields["employee"].read_only = True
        return fields


class OvertimeViewSet(_PersonalTimeViewSet):
    """Heures supplémentaires : saisies, puis approuvées ou refusées par le responsable."""

    queryset = Overtime.objects.select_related("employee", "decided_by")
    serializer_class = OvertimeSerializer
    filterset_class = OvertimeFilter
    ordering = ["-starts_at"]

    def perform_create(self, serializer):
        serializer.instance = services.save_overtime(
            Overtime(**serializer.validated_data), actor=self.request.user
        )

    def perform_update(self, serializer):
        overtime = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(overtime, field, value)
        services.save_overtime(overtime, actor=self.request.user)

    def perform_destroy(self, instance):
        services.delete_overtime(instance, actor=self.request.user)

    def _decide(self, approve: bool):
        overtime = services.decide_overtime(
            self.get_object(), actor=self.request.user, approve=approve
        )
        return Response(self.get_serializer(overtime).data)

    @extend_schema(request=None, responses=OvertimeSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._decide(True)

    @extend_schema(request=None, responses=OvertimeSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._decide(False)


class DayHoursSerializer(serializers.Serializer):
    day = serializers.DateField()
    hours = serializers.DecimalField(max_digits=7, decimal_places=2)


class SlotSerializer(serializers.Serializer):
    day = serializers.DateField()
    code = serializers.CharField()
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()
    hours = serializers.DecimalField(max_digits=5, decimal_places=2)


class HolidayRowSerializer(serializers.ModelSerializer):
    class Meta:
        model = Holiday
        fields = ["day", "name"]


class OnCallTurnSerializer(serializers.ModelSerializer):
    phone = serializers.CharField(read_only=True)

    class Meta:
        model = OnCallShift
        fields = ["id", "starts_at", "ends_at", "phone"]


class ScheduleSerializer(serializers.Serializer):
    has_calendar = serializers.BooleanField()
    days = DayHoursSerializer(many=True)
    total = serializers.DecimalField(max_digits=8, decimal_places=2)
    slots = SlotSerializer(many=True)
    absences = AbsenceSerializer(many=True)
    overtime = OvertimeSerializer(many=True)
    holidays = HolidayRowSerializer(many=True)
    on_call = OnCallTurnSerializer(many=True)


class MemberCapacitySerializer(serializers.Serializer):
    employee = serializers.UUIDField(source="employee.pk")
    employee_name = serializers.CharField(source="employee.full_name")
    total = serializers.DecimalField(max_digits=8, decimal_places=2)


class TeamCapacitySerializer(serializers.Serializer):
    members = MemberCapacitySerializer(many=True)
    days = DayHoursSerializer(many=True)
    total = serializers.DecimalField(max_digits=9, decimal_places=2)


class EmployeeScheduleMixin:
    """`GET /employees/{id}/schedule/` : créneaux, capacité, absences, heures sup., fériés."""

    @extend_schema(parameters=PERIOD_PARAMETERS, responses=ScheduleSerializer)
    @action(detail=True, methods=["get"])
    def schedule(self, request, pk=None):
        employee = self.get_object()
        start, end = period(request)
        slots = availability.shifts(employee, start, end)
        result = availability.capacity(employee, start, end, slots=slots)
        overlapping = Q(starts_at__date__lte=end, ends_at__date__gte=start)
        site = employee.site
        data = {
            **result,
            "slots": [slot.__dict__ for slot in slots],
            "absences": Absence.objects.filter(overlapping, employee=employee).select_related(
                "employee"
            ),
            "overtime": Overtime.objects.filter(overlapping, employee=employee).select_related(
                "employee", "decided_by"
            ),
            "holidays": Holiday.objects.filter(
                organisation_id=employee.organisation_id,
                country=site.country,
                day__range=(start, end),
            ).filter(Q(site__isnull=True) | Q(site_id=site.pk)),
            "on_call": OnCallShift.objects.filter(overlapping, employee=employee).select_related(
                "employee"
            ),
        }
        context = self.get_serializer_context()
        return Response(ScheduleSerializer(data, context=context).data)


class TeamCapacityMixin:
    """`GET /teams/{id}/capacity/` : capacité de l'équipe et de chaque membre actif."""

    @extend_schema(parameters=PERIOD_PARAMETERS, responses=TeamCapacitySerializer)
    @action(detail=True, methods=["get"])
    def capacity(self, request, pk=None):
        team = self.get_object()
        start, end = period(request)
        return Response(TeamCapacitySerializer(availability.team_capacity(team, start, end)).data)
