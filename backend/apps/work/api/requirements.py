"""Exigences d'un OT (lot 14.2, règle 13) : `GET/PATCH /work-orders/{id}/requirements/`
(PATCH remplace toutes les exigences)."""

from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.people.models import CertificationType, Skill
from apps.work.permissions import can_change
from apps.work.services import requirements as services


class RequiredSkillSerializer(serializers.Serializer):
    skill = serializers.UUIDField()
    skill_name = serializers.CharField(read_only=True)
    min_level = serializers.IntegerField(min_value=1, max_value=4)


class RequirementsSerializer(serializers.Serializer):
    certification_types = serializers.ListField(child=serializers.UUIDField())
    skills = RequiredSkillSerializer(many=True)
    machine_qualification = serializers.BooleanField()


def _payload(work_order) -> dict:
    return {
        "certification_types": [row.pk for row in work_order.required_certifications.all()],
        "skills": [
            {"skill": row.skill_id, "skill_name": row.skill.name, "min_level": row.min_level}
            for row in work_order.required_skills.select_related("skill")
        ],
        "machine_qualification": work_order.requires_machine_qualification,
    }


class RequirementsMixin:
    """Habilitations, compétences et formation machine exigées par l'OT."""

    @extend_schema(request=RequirementsSerializer, responses=RequirementsSerializer)
    @action(detail=True, methods=["get", "patch"], pagination_class=None)
    def requirements(self, request, pk=None):
        work_order = self.get_object()
        if request.method == "PATCH":
            if not can_change(request.user, work_order):
                raise PermissionDenied
            payload = RequirementsSerializer(data=request.data)
            payload.is_valid(raise_exception=True)
            data = payload.validated_data
            organisation_id = work_order.organisation_id
            types = list(
                CertificationType.objects.filter(
                    organisation_id=organisation_id, pk__in=data["certification_types"]
                )
            )
            known = {
                skill.pk: skill
                for skill in Skill.objects.filter(
                    organisation_id=organisation_id, pk__in=[row["skill"] for row in data["skills"]]
                )
            }
            if len(types) != len(set(data["certification_types"])) or len(known) != len(
                {row["skill"] for row in data["skills"]}
            ):
                raise serializers.ValidationError({"certification_types": ["Valeur inconnue."]})
            services.set_requirements(
                work_order,
                user=request.user,
                certification_types=types,
                skills=[(known[row["skill"]], row["min_level"]) for row in data["skills"]],
                machine_qualification=data["machine_qualification"],
            )
        return Response(RequirementsSerializer(_payload(work_order)).data)
