import base64
import binascii

from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.assets.models import Asset
from apps.work.models import FailureCode


class ClosureSerializer(serializers.Serializer):
    """Codes de défaillance, composant défaillant et rapport (avec la version de l'OT)."""

    version = serializers.IntegerField(min_value=1)
    failure_class = serializers.PrimaryKeyRelatedField(
        queryset=FailureCode.objects.none(), allow_null=True, required=False
    )
    failure_problem = serializers.PrimaryKeyRelatedField(
        queryset=FailureCode.objects.none(), allow_null=True, required=False
    )
    failure_cause = serializers.PrimaryKeyRelatedField(
        queryset=FailureCode.objects.none(), allow_null=True, required=False
    )
    failure_remedy = serializers.PrimaryKeyRelatedField(
        queryset=FailureCode.objects.none(), allow_null=True, required=False
    )
    failed_component = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.none(), allow_null=True, required=False
    )
    completion_report = serializers.CharField(allow_blank=True, required=False)
    # Bloc 1 : « Autre — à classer » et constat du technicien.
    failure_to_classify = serializers.BooleanField(required=False)
    failure_observed = serializers.CharField(allow_blank=True, required=False)

    def get_fields(self):
        fields = super().get_fields()
        work_order = self.context.get("work_order")
        if work_order is not None:
            codes = FailureCode.objects.filter(organisation_id=work_order.organisation_id)
            for name in ("failure_class", "failure_problem", "failure_cause", "failure_remedy"):
                fields[name].queryset = codes
            fields["failed_component"].queryset = Asset.objects.filter(site_id=work_order.site_id)
        return fields


class SignatureImageField(serializers.CharField):
    """Image PNG en data URL (« data:image/png;base64,… »), décodée en octets."""

    def to_internal_value(self, data):
        text = super().to_internal_value(data)
        if "," in text:
            text = text.split(",", 1)[1]
        try:
            return base64.b64decode(text, validate=True)
        except (binascii.Error, ValueError):
            raise serializers.ValidationError(_("Signature attendue au format PNG.")) from None


class SignatureSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    image = SignatureImageField()


class ClosureCheckSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    ok = serializers.BooleanField()
