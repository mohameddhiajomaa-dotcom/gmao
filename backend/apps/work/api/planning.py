"""API du planning (lot 17, 03 § 12) : `/planning/…`."""

from datetime import date

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import Site
from apps.people.models import Employee
from apps.work.models import WorkOrder, WorkOrderAssignment
from apps.work.services import planning

SITE = OpenApiParameter("site", str, required=True)
TEAM = OpenApiParameter("team", str)


def _site(request) -> Site:
    raw = request.query_params.get("site")
    if not raw and request.method != "GET":
        raw = request.data.get("site")
    if not raw:
        raise ValidationError({"site": ["Ce champ est obligatoire."]})
    try:
        site = Site.objects.filter(pk=raw, organisation_id=request.user.organisation_id).first()
    except (ValueError, DjangoValidationError):
        site = None
    if site is None:
        raise Http404
    return site


def _day(request, name: str) -> date:
    raw = request.query_params.get(name)
    try:
        return date.fromisoformat(raw)
    except (TypeError, ValueError):
        raise ValidationError({name: ["Date attendue (AAAA-MM-JJ)."]}) from None


def _call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except DjangoValidationError as error:
        raise ValidationError(error.message_dict) from None


class PlanningTradeSerializer(serializers.Serializer):
    trade = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    hours = serializers.DecimalField(max_digits=9, decimal_places=2)


class PlanningLocationSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()


class PlanningMachineSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()


class PlanningTradeRefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()


class WorkOrderFieldsMixin(serializers.Serializer):
    """Champs d'OT du filtre et des synthèses du Planning (bloc 6.4)."""

    wo_type = serializers.UUIDField(allow_null=True)
    wo_type_label = serializers.CharField()
    wo_category = serializers.CharField()
    team = serializers.UUIDField(allow_null=True)
    team_name = serializers.CharField()
    pm_due_date = serializers.DateField(allow_null=True)
    due_week_start = serializers.DateField(allow_null=True)
    due_week_end = serializers.DateField(allow_null=True)
    out_of_week = serializers.BooleanField()
    overdue = serializers.BooleanField()
    asset_criticality = serializers.CharField()
    asset_class = serializers.UUIDField(allow_null=True)
    machine = PlanningMachineSerializer(allow_null=True)
    locations = PlanningLocationSerializer(many=True)


class BacklogRowSerializer(WorkOrderFieldsMixin):
    id = serializers.UUIDField()
    code = serializers.CharField()
    title = serializers.CharField()
    priority = serializers.IntegerField()
    wo_type_label = serializers.CharField()
    asset_code = serializers.CharField()
    site = serializers.UUIDField()
    team = serializers.UUIDField(allow_null=True)
    team_name = serializers.CharField()
    due_date = serializers.DateTimeField(allow_null=True)
    base_state = serializers.CharField()
    hours_to_plan = serializers.DecimalField(max_digits=9, decimal_places=2)
    trades = PlanningTradeSerializer(many=True)
    assignment = serializers.UUIDField(allow_null=True)


class PlanningResourceSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    team = serializers.UUIDField(allow_null=True)
    team_name = serializers.CharField()
    trades = PlanningTradeRefSerializer(many=True)
    primary_trade = serializers.UUIDField(allow_null=True)


class PlanningEventSerializer(WorkOrderFieldsMixin):
    id = serializers.UUIDField()
    work_order = serializers.UUIDField()
    code = serializers.CharField()
    title = serializers.CharField()
    employee = serializers.UUIDField(allow_null=True)
    start = serializers.DateTimeField(allow_null=True)
    end = serializers.DateTimeField(allow_null=True)
    hours = serializers.DecimalField(max_digits=9, decimal_places=2)
    priority = serializers.IntegerField()
    base_state = serializers.CharField()
    trade_code = serializers.CharField()
    check_result = serializers.CharField()
    to_reassign = serializers.BooleanField()
    editable = serializers.BooleanField()


class PlanningAbsenceSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    employee = serializers.UUIDField()
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()
    absence_type = serializers.CharField()


class PlanningOnCallSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    employee = serializers.UUIDField()
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()


class PlanningHolidaySerializer(serializers.Serializer):
    day = serializers.DateField()
    name = serializers.CharField()


class PlanningOverloadSerializer(serializers.Serializer):
    employee = serializers.UUIDField()
    day = serializers.DateField()
    load = serializers.DecimalField(max_digits=9, decimal_places=2)
    capacity = serializers.DecimalField(max_digits=9, decimal_places=2)


class PlanningShiftSerializer(serializers.Serializer):
    employee = serializers.UUIDField()
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()
    code = serializers.CharField()


class PlanningLoadSerializer(PlanningOverloadSerializer):
    """Charge et capacité d'une personne pour un jour (bloc 6.1)."""


class PlanningEventsSerializer(serializers.Serializer):
    resources = PlanningResourceSerializer(many=True)
    assignments = PlanningEventSerializer(many=True)
    absences = PlanningAbsenceSerializer(many=True)
    on_call = PlanningOnCallSerializer(many=True)
    holidays = PlanningHolidaySerializer(many=True)
    overloads = PlanningOverloadSerializer(many=True)
    shifts = PlanningShiftSerializer(many=True)
    loads = PlanningLoadSerializer(many=True)


class ToReassignSerializer(PlanningEventSerializer):
    employee_name = serializers.CharField()
    reason = serializers.CharField()


class BacklogView(APIView):
    """OT approuvés à planifier (heures sans intervenant ou sans créneau)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[SITE, TEAM, OpenApiParameter("trade", str)],
        responses=BacklogRowSerializer(many=True),
    )
    def get(self, request):
        site = _site(request)
        rows = planning.backlog(
            request.user,
            site_id=site.pk,
            team_id=request.query_params.get("team") or None,
            trade_id=request.query_params.get("trade") or None,
        )
        return Response(BacklogRowSerializer(rows, many=True).data)


class EventsView(APIView):
    """Affectations planifiées, absences, astreintes, jours fériés et surcharges d'une période."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            SITE,
            TEAM,
            OpenApiParameter("from", str, required=True),
            OpenApiParameter("to", str, required=True),
        ],
        responses=PlanningEventsSerializer,
    )
    def get(self, request):
        site = _site(request)
        result = _call(
            planning.events,
            request.user,
            site_id=site.pk,
            start=_day(request, "from"),
            end=_day(request, "to"),
            team_id=request.query_params.get("team") or None,
        )
        return Response(PlanningEventsSerializer(result).data)


class ToReassignView(APIView):
    """Affectations touchées par une absence (règle 15)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(parameters=[SITE], responses=ToReassignSerializer(many=True))
    def get(self, request):
        site = _site(request)
        rows = planning.to_reassign(request.user, site_id=site.pk)
        return Response(ToReassignSerializer(rows, many=True).data)


class PlanningScheduleSerializer(serializers.Serializer):
    work_order = serializers.UUIDField(required=False)
    employee = serializers.UUIDField(required=False)
    start = serializers.DateTimeField()
    end = serializers.DateTimeField()
    override_reason = serializers.CharField(required=False, allow_blank=True)
    confirm_reason = serializers.CharField(
        required=False,
        allow_null=True,
        allow_blank=True,
        help_text="Confirmation d'un déplacement contrôlé (bloc 6.2) ; null = non confirmé.",
    )


class PlanningScheduleResultSerializer(serializers.Serializer):
    assignment = PlanningEventSerializer()
    warnings = serializers.ListField(child=serializers.CharField())


class OutOfWeekSerializer(serializers.Serializer):
    due_date = serializers.DateField()
    week_start = serializers.DateField()
    week_end = serializers.DateField()
    week_number = serializers.IntegerField()
    placed_on = serializers.DateField()
    gap_days = serializers.IntegerField()


class TeamChangeSerializer(serializers.Serializer):
    from_team = serializers.UUIDField()
    from_team_name = serializers.CharField()
    to_team = serializers.UUIDField()
    to_team_name = serializers.CharField()
    from_employee_name = serializers.CharField()
    to_employee_name = serializers.CharField()


class MoveLoadSerializer(serializers.Serializer):
    day = serializers.DateField()
    before = serializers.DecimalField(max_digits=9, decimal_places=2)
    after = serializers.DecimalField(max_digits=9, decimal_places=2)
    capacity = serializers.DecimalField(max_digits=9, decimal_places=2)


class MoveChecksSerializer(serializers.Serializer):
    out_of_week = OutOfWeekSerializer(allow_null=True)
    team_change = TeamChangeSerializer(allow_null=True)
    load = MoveLoadSerializer()
    reason_required = serializers.BooleanField()
    can_confirm = serializers.BooleanField()


class ScheduleConfirmationSerializer(serializers.Serializer):
    """409 : déplacement à confirmer (bloc 6.2)."""

    detail = serializers.CharField()
    confirmation = MoveChecksSerializer()


def _in_org(model, pk, user, **lookup):
    try:
        row = model.objects.filter(pk=pk, **lookup).first()
    except (ValueError, DjangoValidationError):
        row = None
    if row is None:
        raise Http404
    return row


class _ScheduleMixin:
    permission_classes = [IsAuthenticated]

    def _run(self, request, work_order, employee, assignment=None):
        data = self.validated
        try:
            result, warnings = _call(
                planning.schedule,
                work_order,
                user=request.user,
                employee=employee,
                start=data["start"],
                end=data["end"],
                assignment=assignment,
                override_reason=data.get("override_reason", ""),
                confirm_reason=data.get("confirm_reason"),
            )
        except planning.ConfirmationRequiredError as pending:
            payload = {
                "detail": "Confirmation requise.",
                "confirmation": {
                    **pending.checks,
                    "reason_required": pending.reason_required,
                    "can_confirm": pending.can_confirm,
                },
            }
            return Response(
                ScheduleConfirmationSerializer(payload).data, status=status.HTTP_409_CONFLICT
            )
        result = WorkOrderAssignment.objects.select_related("work_order", "trade").get(pk=result.pk)
        return {"assignment": planning._event(result), "warnings": warnings}


class ScheduleView(_ScheduleMixin, APIView):
    """Déposer un OT du backlog sur une personne et un créneau."""

    @extend_schema(
        request=PlanningScheduleSerializer,
        responses={201: PlanningScheduleResultSerializer, 409: ScheduleConfirmationSerializer},
    )
    def post(self, request):
        serializer = PlanningScheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.validated = serializer.validated_data
        organisation = request.user.organisation_id
        if "work_order" not in self.validated or "employee" not in self.validated:
            raise ValidationError({"work_order": ["OT et personne obligatoires."]})
        work_order = _in_org(
            WorkOrder, self.validated["work_order"], request.user, organisation_id=organisation
        )
        employee = _in_org(
            Employee, self.validated["employee"], request.user, organisation_id=organisation
        )
        result = self._run(request, work_order, employee)
        if isinstance(result, Response):
            return result
        return Response(
            PlanningScheduleResultSerializer(result).data, status=status.HTTP_201_CREATED
        )


class ScheduleDetailView(_ScheduleMixin, APIView):
    """Déplacer, étirer ou réaffecter un créneau."""

    @extend_schema(
        request=PlanningScheduleSerializer,
        responses={200: PlanningScheduleResultSerializer, 409: ScheduleConfirmationSerializer},
    )
    def patch(self, request, pk):
        serializer = PlanningScheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.validated = serializer.validated_data
        organisation = request.user.organisation_id
        assignment = _in_org(
            WorkOrderAssignment,
            pk,
            request.user,
            work_order__organisation_id=organisation,
        )
        employee = assignment.employee
        if "employee" in self.validated:
            employee = _in_org(
                Employee, self.validated["employee"], request.user, organisation_id=organisation
            )
        if employee is None:
            raise ValidationError({"employee": ["Ce champ est obligatoire."]})
        result = self._run(request, assignment.work_order, employee, assignment)
        if isinstance(result, Response):
            return result
        return Response(PlanningScheduleResultSerializer(result).data)


class CandidateIssueSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(
        choices=[
            "AVAILABILITY",
            "TRADE",
            "SKILL",
            "CERTIFICATION",
            "QUALIFICATION",
            # Lot 23.1 : intervenants externes (INDUCTION = règle 14, jamais forçable).
            "INDUCTION",
            "PERIOD",
            "PREVENTION_PLAN",
        ]
    )
    message = serializers.CharField()


class CandidateSerializer(serializers.Serializer):
    employee = serializers.UUIDField()
    name = serializers.CharField()
    team_name = serializers.CharField()
    ok = serializers.BooleanField()
    issues = CandidateIssueSerializer(many=True)
    load_hours = serializers.DecimalField(max_digits=9, decimal_places=2)
    capacity_hours = serializers.DecimalField(max_digits=9, decimal_places=2)


class LoadRowSerializer(serializers.Serializer):
    week = serializers.DateField()
    trade = serializers.UUIDField(allow_null=True)
    code = serializers.CharField()
    name = serializers.CharField()
    load = serializers.DecimalField(max_digits=9, decimal_places=2)
    capacity = serializers.DecimalField(max_digits=9, decimal_places=2)


class PendingTradeSerializer(serializers.Serializer):
    trade = serializers.UUIDField(allow_null=True)
    code = serializers.CharField()
    name = serializers.CharField()
    hours = serializers.DecimalField(max_digits=9, decimal_places=2)


class LoadCapacitySerializer(serializers.Serializer):
    weeks = serializers.ListField(child=serializers.DateField())
    rows = LoadRowSerializer(many=True)
    backlog = PendingTradeSerializer(many=True)


def _moment(request, name: str):
    from django.utils.dateparse import parse_datetime

    value = parse_datetime(request.query_params.get(name) or "")
    if value is None:
        raise ValidationError({name: ["Date et heure attendues."]})
    return value


class CandidatesView(APIView):
    """Intervenants proposés pour un OT et un créneau (SPEC 9.9)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter("work_order", str, required=True),
            OpenApiParameter("start", str, required=True),
            OpenApiParameter("end", str, required=True),
            OpenApiParameter("trade", str),
        ],
        responses=CandidateSerializer(many=True),
    )
    def get(self, request):
        from apps.people.models import Trade

        organisation = request.user.organisation_id
        work_order = _in_org(
            WorkOrder,
            request.query_params.get("work_order"),
            request.user,
            organisation_id=organisation,
        )
        trade = None
        if request.query_params.get("trade"):
            trade = _in_org(
                Trade, request.query_params["trade"], request.user, organisation_id=organisation
            )
        rows = _call(
            planning.candidates,
            work_order,
            user=request.user,
            start=_moment(request, "start"),
            end=_moment(request, "end"),
            trade=trade,
        )
        return Response(CandidateSerializer(rows, many=True).data)


class LoadCapacityView(APIView):
    """Charge et capacité par métier et par semaine."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            SITE,
            TEAM,
            OpenApiParameter("from", str, required=True),
            OpenApiParameter("weeks", int),
        ],
        responses=LoadCapacitySerializer,
    )
    def get(self, request):
        site = _site(request)
        try:
            weeks = int(request.query_params.get("weeks", 4))
        except ValueError:
            raise ValidationError({"weeks": ["Nombre attendu."]}) from None
        result = _call(
            planning.load_capacity,
            request.user,
            site_id=site.pk,
            start=_day(request, "from"),
            weeks=weeks,
            team_id=request.query_params.get("team") or None,
        )
        return Response(LoadCapacitySerializer(result).data)
