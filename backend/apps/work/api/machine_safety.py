"""`GET/PUT /assets/{id}/safety/` (bloc 3.1, E57) : sécurité de la machine."""

from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.models import LookupValue
from apps.core.rbac import has_site_perm
from apps.people.models import CertificationType
from apps.work.models import EnergyType, MachineSafetyProfile, PermitType
from apps.work.services import machine_safety


class SafetyValueSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    label = serializers.CharField()


class SafetyCertificationSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()


class IsolationPointSerializer(serializers.Serializer):
    sequence = serializers.IntegerField(read_only=True)
    energy_type = serializers.ChoiceField(choices=EnergyType.choices, default=EnergyType.ELECTRICAL)
    isolation_point = serializers.CharField(max_length=200)
    instruction = serializers.CharField(required=False, allow_blank=True, default="")
    # Lot 19.1 : sectionneur ou vanne du plan d'usine (facultatif).
    safety_point = serializers.UUIDField(required=False, allow_null=True, default=None)
    safety_point_code = serializers.CharField(read_only=True, allow_null=True)
    floor_plan = serializers.UUIDField(read_only=True, allow_null=True)


class MachineSafetySerializer(serializers.Serializer):
    hazards = SafetyValueSerializer(many=True)
    hazard_notes = serializers.CharField(allow_blank=True)
    ppe = SafetyValueSerializer(many=True)
    required_certifications = SafetyCertificationSerializer(many=True)
    requires_permit = serializers.BooleanField()
    permit_type = serializers.CharField(allow_blank=True)
    isolation_points = IsolationPointSerializer(many=True)
    can_edit = serializers.BooleanField()
    updated_at = serializers.DateTimeField(allow_null=True)
    updated_by_name = serializers.CharField(allow_null=True)


class MachineSafetyInputSerializer(serializers.Serializer):
    """Remplacement complet : les listes sont obligatoires (vides pour effacer), un corps
    incomplet est refusé plutôt que de vider la fiche."""

    hazard_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=True)
    hazard_notes = serializers.CharField(required=False, allow_blank=True, default="")
    ppe_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=True)
    certification_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=True)
    requires_permit = serializers.BooleanField()
    permit_type = serializers.ChoiceField(
        choices=[("", "—"), *PermitType.choices], required=False, default=""
    )
    isolation_points = IsolationPointSerializer(many=True, allow_empty=True)


def _values(rows) -> list[dict]:
    return [{"id": row.pk, "label": row.label_fr} for row in rows]


def _data(profile: MachineSafetyProfile | None, can_edit: bool) -> dict:
    if profile is None:
        return {
            "hazards": [],
            "hazard_notes": "",
            "ppe": [],
            "required_certifications": [],
            "requires_permit": False,
            "permit_type": "",
            "isolation_points": [],
            "can_edit": can_edit,
            "updated_at": None,
            "updated_by_name": None,
        }
    return {
        "hazards": _values(profile.hazards.order_by("rank")),
        "hazard_notes": profile.hazard_notes,
        "ppe": _values(profile.ppe.order_by("rank")),
        "required_certifications": [
            {"id": row.pk, "name": row.name} for row in profile.required_certifications.all()
        ],
        "requires_permit": profile.requires_permit,
        "permit_type": profile.permit_type,
        "isolation_points": [
            {
                "sequence": point.sequence,
                "energy_type": point.energy_type,
                "isolation_point": point.isolation_point,
                "instruction": point.instruction,
                "safety_point": point.safety_point_id,
                "safety_point_code": point.safety_point.code if point.safety_point_id else None,
                "floor_plan": point.safety_point.floor_plan_id if point.safety_point_id else None,
            }
            for point in profile.isolation_points.select_related("safety_point")
        ],
        "can_edit": can_edit,
        "updated_at": profile.updated_at,
        "updated_by_name": profile.updated_by.full_name if profile.updated_by_id else None,
    }


class MachineSafetyView(APIView):
    permission_classes = [IsAuthenticated]

    def _asset(self, request, pk):
        from apps.assets.models import Asset

        asset = Asset.objects.filter(pk=pk, site__organisation_id=request.user.organisation_id)
        asset = asset.select_related("site").first()
        if asset is None or not has_site_perm(request.user, "assets.view_asset", asset.site_id):
            raise Http404
        return asset

    @extend_schema(responses=MachineSafetySerializer)
    def get(self, request, pk):
        asset = self._asset(request, pk)
        can_edit = has_site_perm(request.user, machine_safety.EDIT_PERM, asset.site_id)
        profile = MachineSafetyProfile.objects.filter(asset=asset).first()
        return Response(MachineSafetySerializer(_data(profile, can_edit)).data)

    @extend_schema(request=MachineSafetyInputSerializer, responses=MachineSafetySerializer)
    def put(self, request, pk):
        asset = self._asset(request, pk)
        if not has_site_perm(request.user, machine_safety.EDIT_PERM, asset.site_id):
            raise PermissionDenied
        payload = MachineSafetyInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        organisation_id = asset.site.organisation_id
        lookups = LookupValue.objects.filter(organisation_id=organisation_id)
        profile = machine_safety.save_profile(
            asset,
            user=request.user,
            hazards=list(lookups.filter(pk__in=data["hazard_ids"])),
            hazard_notes=data["hazard_notes"],
            ppe=list(lookups.filter(pk__in=data["ppe_ids"])),
            certifications=list(
                CertificationType.objects.filter(
                    organisation_id=organisation_id, pk__in=data["certification_ids"]
                )
            ),
            requires_permit=data["requires_permit"],
            permit_type=data["permit_type"],
            points=[dict(point) for point in data["isolation_points"]],
        )
        return Response(MachineSafetySerializer(_data(profile, True)).data)
