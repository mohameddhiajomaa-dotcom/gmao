"""Paramètres et réponses des indicateurs (E34)."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.analytics.services.scope import Scope
from apps.assets.models import Asset, NodeType
from apps.locations.models import Location

MAX_MONTHS = 36


def default_period(today: date) -> tuple[date, date]:
    """Les 12 derniers mois civils, mois en cours compris : du 1er du mois il y a 11 mois à
    aujourd'hui (dates incluses)."""
    first = today.replace(day=1)
    for _month in range(11):
        first = (first - timedelta(days=1)).replace(day=1)
    return first, today


class KpiQuerySerializer(serializers.Serializer):
    site = serializers.UUIDField(required=False)
    location = serializers.UUIDField(required=False)
    asset = serializers.UUIDField(required=False)
    include_components = serializers.BooleanField(required=False, default=True)
    # « from » est un mot réservé : le champ est déclaré dans `get_fields`.
    to = serializers.DateField(required=False)

    def get_fields(self):
        fields = super().get_fields()
        fields["from"] = serializers.DateField(required=False)
        return fields

    def validate(self, attrs):
        sites = self.context["sites"]  # QuerySet des sites lisibles
        errors: dict[str, list[str]] = {}
        site_ids = [site.pk for site in sites]
        site_id = attrs.get("site")
        if site_id is not None:
            if site_id not in site_ids:
                errors["site"] = [_("Inconnu.")]
            else:
                site_ids = [site_id]
        location = asset = None
        if attrs.get("location") and attrs.get("asset"):
            errors["asset"] = [_("Choisissez un emplacement ou une machine.")]
        elif attrs.get("location"):
            location = Location.objects.filter(pk=attrs["location"], site_id__in=site_ids).first()
            if location is None:
                errors["location"] = [_("Inconnu.")]
        elif attrs.get("asset"):
            asset = Asset.objects.filter(pk=attrs["asset"], site_id__in=site_ids).first()
            if asset is None:
                errors["asset"] = [_("Inconnu.")]
        tz = ZoneInfo(self.context["timezone"])
        start, end = default_period(timezone.localdate(timezone=tz))
        start = attrs.get("from") or start
        end = attrs.get("to") or end
        if end < start:
            errors["to"] = [_("La fin précède le début.")]
        elif (end.year - start.year) * 12 + end.month - start.month + 1 > MAX_MONTHS:
            errors["from"] = [_("Période limitée à 36 mois.")]
        if errors:
            raise serializers.ValidationError(errors)
        attrs["scope"] = Scope(
            site_ids=tuple(site_ids),
            start=datetime.combine(start, time.min, tzinfo=tz),
            end=datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz),
            asset=asset,
            location=location,
            include_components=attrs.get("include_components", True),
            tz=tz,
        )
        attrs["period"] = {"from": start, "to": end}
        attrs["machine"] = (
            asset if asset is not None and asset.node_type == NodeType.MACHINE else None
        )
        return attrs


def _money(**kwargs):
    return serializers.DecimalField(max_digits=16, decimal_places=3, **kwargs)


class PeriodSerializer(serializers.Serializer):
    to = serializers.DateField()

    def get_fields(self):
        fields = super().get_fields()
        fields["from"] = serializers.DateField()
        return fields


class ReliabilitySerializer(serializers.Serializer):
    machines = serializers.IntegerField()
    failures = serializers.IntegerField()
    operating_hours = serializers.FloatField()
    downtime_hours = serializers.FloatField()
    mtbf_hours = serializers.FloatField(allow_null=True)
    mttr_hours = serializers.FloatField(allow_null=True)
    availability = serializers.FloatField(allow_null=True)
    production_loss = _money()
    request_response_hours = serializers.FloatField(allow_null=True)
    classified_rate = serializers.FloatField(allow_null=True)


class CostTotalsSerializer(serializers.Serializer):
    labor = _money(allow_null=True)
    parts = _money()
    services = _money()
    total = _money(allow_null=True)
    production_loss = _money()
    work_orders = serializers.IntegerField()


class KpiSummarySerializer(serializers.Serializer):
    period = PeriodSerializer()
    reliability = ReliabilitySerializer()
    costs = CostTotalsSerializer()
    replacement_ratio = serializers.FloatField(allow_null=True)
    labor_cost_visible = serializers.BooleanField()


class CostsByMonthRowSerializer(serializers.Serializer):
    month = serializers.DateField()
    labor = _money(allow_null=True)
    parts = _money()
    services = _money()
    total = _money(allow_null=True)
    production_loss = _money()


class TopAssetSerializer(serializers.Serializer):
    asset_id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    failures = serializers.IntegerField()
    downtime_hours = serializers.FloatField()
    production_loss = _money()
    # Lot 22.2 : coût des pannes (hors main-d'œuvre sans le droit), criticité, AMDEC.
    cost = _money()
    criticality = serializers.CharField(allow_null=True)
    fmea_max_criticality = serializers.IntegerField(allow_null=True)
    fmea = serializers.UUIDField(allow_null=True)


class ParetoMachineRowSerializer(serializers.Serializer):
    asset_id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    count = serializers.IntegerField()
    downtime_hours = serializers.FloatField(required=False)
    cost = _money(required=False)
    cumulative_percent = serializers.FloatField()


class FailureParetoSerializer(serializers.Serializer):
    by = serializers.ChoiceField(choices=["machine", "cost"])
    labor_included = serializers.BooleanField()
    rows = ParetoMachineRowSerializer(many=True)


class ComponentTypeRowSerializer(serializers.Serializer):
    asset_class = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    components = serializers.IntegerField()
    failures = serializers.IntegerField()
    operating_hours = serializers.FloatField()
    downtime_hours = serializers.FloatField()
    mtbf_hours = serializers.FloatField(allow_null=True)
    mttr_hours = serializers.FloatField(allow_null=True)


class CostBreakdownRowSerializer(serializers.Serializer):
    id = serializers.UUIDField(allow_null=True)
    code = serializers.CharField()
    name = serializers.CharField()
    total = _money(allow_null=True)
    production_loss = _money()
    work_orders = serializers.IntegerField()


class FailureHistoryRowSerializer(serializers.Serializer):
    work_order = serializers.UUIDField()
    code = serializers.CharField()
    title = serializers.CharField()
    state = serializers.CharField()
    occurred_at = serializers.DateTimeField()
    start = serializers.DateTimeField(allow_null=True)
    end = serializers.DateTimeField(allow_null=True)
    downtime_hours = serializers.FloatField()
    target_code = serializers.CharField()
    symptom = serializers.CharField()
    mode = serializers.CharField()
    mode_code = serializers.CharField()
    cause = serializers.CharField()
    remedy = serializers.CharField()
    component_code = serializers.CharField()
    to_classify = serializers.BooleanField()
    observed = serializers.CharField()
    production_loss = serializers.DecimalField(max_digits=14, decimal_places=3, allow_null=True)


class FailureParetoRowSerializer(serializers.Serializer):
    mode = serializers.CharField()
    code = serializers.CharField()
    count = serializers.IntegerField()
    downtime_hours = serializers.FloatField()
    to_classify = serializers.BooleanField()


class FailureAnalysisSerializer(serializers.Serializer):
    rows = FailureHistoryRowSerializer(many=True)
    pareto = FailureParetoRowSerializer(many=True)
    classified_rate = serializers.FloatField(allow_null=True)
    to_classify = serializers.IntegerField()
