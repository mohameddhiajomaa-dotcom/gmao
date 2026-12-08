"""Mon espace (lot 24.3, SPEC 9.11, E79) : ce qui concerne la personne liée au compte.

Ses OT ouverts, ses affectations des 14 prochains jours, ses astreintes à venir, ses heures de
la semaine et l'état de sa feuille, ses compétences, habilitations, formations et EPI. Aucun coût.
Un compte sans fiche du personnel reçoit `employee: null` et des listes vides."""

from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.people.models import (
    Certification,
    EmployeeSkill,
    OnCallShift,
    PpeIssue,
    TrainingParticipation,
)
from apps.work.models import WorkOrder, WorkOrderAssignment
from apps.work.models.workflow import OPEN_STATES
from apps.work.permissions import employee_of
from apps.work.services import timesheets

LIMIT = 20


class SpaceEmployeeSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    employee_number = serializers.CharField()
    job_title_name = serializers.CharField(allow_null=True)
    team_name = serializers.CharField(allow_null=True)
    site_code = serializers.CharField()


class SpaceWorkOrderSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    code = serializers.CharField()
    title = serializers.CharField()
    status_label = serializers.CharField()
    priority = serializers.CharField(allow_null=True)


class SpaceAssignmentSerializer(serializers.Serializer):
    work_order = serializers.UUIDField()
    code = serializers.CharField()
    title = serializers.CharField()
    start = serializers.DateTimeField()
    end = serializers.DateTimeField(allow_null=True)
    planned_hours = serializers.DecimalField(max_digits=7, decimal_places=2)


class SpaceOnCallSerializer(serializers.Serializer):
    starts_at = serializers.DateTimeField()
    ends_at = serializers.DateTimeField()


class SpaceWeekSerializer(serializers.Serializer):
    week_start = serializers.DateField()
    hours = serializers.DecimalField(max_digits=7, decimal_places=2)
    capacity = serializers.DecimalField(max_digits=7, decimal_places=2)
    timesheet_status = serializers.CharField(allow_null=True)
    last_week_status = serializers.CharField(allow_null=True)


class SpaceSkillSerializer(serializers.Serializer):
    skill_name = serializers.CharField()
    level = serializers.IntegerField()


class SpaceCertificationSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    obtained_on = serializers.DateField()
    expires_on = serializers.DateField(allow_null=True)


class SpaceTrainingSerializer(serializers.Serializer):
    title = serializers.CharField()
    starts_on = serializers.DateField()
    status = serializers.CharField()
    result = serializers.CharField()


class SpacePpeSerializer(serializers.Serializer):
    label = serializers.CharField()
    size = serializers.CharField(allow_blank=True)
    renewal_due_on = serializers.DateField(allow_null=True)


class MySpaceSerializer(serializers.Serializer):
    employee = SpaceEmployeeSerializer(allow_null=True)
    work_orders = SpaceWorkOrderSerializer(many=True)
    assignments = SpaceAssignmentSerializer(many=True)
    on_call = SpaceOnCallSerializer(many=True)
    week = SpaceWeekSerializer(allow_null=True)
    skills = SpaceSkillSerializer(many=True)
    certifications = SpaceCertificationSerializer(many=True)
    trainings = SpaceTrainingSerializer(many=True)
    ppe = SpacePpeSerializer(many=True)


EMPTY = {
    "employee": None,
    "work_orders": [],
    "assignments": [],
    "on_call": [],
    "week": None,
    "skills": [],
    "certifications": [],
    "trainings": [],
    "ppe": [],
}


def _status(employee, week_start):
    sheet = timesheets.sheet_for(employee, week_start)
    return sheet.status if sheet else None


def build(employee) -> dict:
    now = timezone.now()
    orders = (
        WorkOrder.objects.filter(
            pk__in=WorkOrder.objects.filter(base_state__in=OPEN_STATES)
            .filter(Q(lead_employee=employee) | Q(assignments__employee=employee))
            .values("pk")
        )
        .select_related("status")
        .order_by("priority", "code")[:LIMIT]
    )
    assignments = (
        WorkOrderAssignment.objects.filter(
            employee=employee,
            scheduled_start__gte=now - timedelta(hours=12),
            scheduled_start__lt=now + timedelta(days=14),
        )
        .select_related("work_order")
        .order_by("scheduled_start")[:LIMIT]
    )
    week_start = timesheets.current_week(employee)
    week = timesheets.week(employee, week_start)
    return {
        "employee": {
            "id": employee.pk,
            "full_name": employee.full_name,
            "employee_number": employee.employee_number,
            "job_title_name": employee.job_title.name if employee.job_title_id else None,
            "team_name": employee.team.name if employee.team_id else None,
            "site_code": employee.site.code,
        },
        "work_orders": [
            {
                "id": row.pk,
                "code": row.code,
                "title": row.title,
                "status_label": row.status.label_fr if row.status_id else "",
                "priority": str(row.priority) if row.priority is not None else None,
            }
            for row in orders
        ],
        "assignments": [
            {
                "work_order": row.work_order_id,
                "code": row.work_order.code,
                "title": row.work_order.title,
                "start": row.scheduled_start,
                "end": row.scheduled_end,
                "planned_hours": row.planned_hours,
            }
            for row in assignments
        ],
        "on_call": [
            {"starts_at": row.starts_at, "ends_at": row.ends_at}
            for row in OnCallShift.objects.filter(employee=employee, ends_at__gte=now).order_by(
                "starts_at"
            )[:3]
        ],
        "week": {
            "week_start": week_start,
            "hours": week["total"],
            "capacity": week["capacity"],
            "timesheet_status": _status(employee, week_start),
            "last_week_status": _status(employee, week_start - timedelta(days=7)),
        },
        "skills": [
            {"skill_name": row.skill.name, "level": row.level}
            for row in EmployeeSkill.objects.filter(employee=employee)
            .select_related("skill")
            .order_by("skill__name")
        ],
        "certifications": [
            {
                "code": row.certification_type.code,
                "name": row.certification_type.name,
                "obtained_on": row.obtained_on,
                "expires_on": row.expires_on,
            }
            for row in Certification.objects.filter(employee=employee)
            .select_related("certification_type")
            .order_by("certification_type__code", "-obtained_on")
            .distinct("certification_type__code")
        ],
        "trainings": [
            {
                "title": row.training.title,
                "starts_on": row.training.starts_on,
                "status": row.training.status,
                "result": row.result,
            }
            for row in TrainingParticipation.objects.filter(employee=employee)
            .select_related("training")
            .order_by("-training__starts_on")[:LIMIT]
        ],
        "ppe": [
            {"label": row.ppe_type.label_fr, "size": row.size, "renewal_due_on": row.renewal_due_on}
            for row in PpeIssue.objects.filter(employee=employee, returned_on__isnull=True)
            .select_related("ppe_type")
            .order_by("renewal_due_on")
        ],
    }


class MySpaceView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=MySpaceSerializer)
    def get(self, request):
        employee = employee_of(request.user)
        data = EMPTY if employee is None else build(employee)
        return Response(MySpaceSerializer(data).data)
