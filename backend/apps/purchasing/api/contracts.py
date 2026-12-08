"""Contrats et garanties (lot 9)."""

import django_filters
from django.utils import timezone
from rest_framework import serializers

from apps.assets.models import Asset
from apps.core.api.base import SiteScopedViewSet
from apps.core.models import Company
from apps.purchasing.models import Contract
from apps.purchasing.services import contracts as services

VIEW = "purchasing.view_contract"
CHANGE = "purchasing.change_contract"


class ContractSerializer(serializers.ModelSerializer):
    company_name = serializers.CharField(source="company.name", read_only=True)
    site_code = serializers.CharField(source="site.code", read_only=True)
    assets = serializers.PrimaryKeyRelatedField(
        queryset=Asset.objects.none(), many=True, required=False
    )
    asset_codes = serializers.SerializerMethodField()
    days_left = serializers.SerializerMethodField()

    class Meta:
        model = Contract
        fields = [
            "id",
            "site",
            "site_code",
            "company",
            "company_name",
            "code",
            "contract_type",
            "title",
            "starts_on",
            "ends_on",
            "amount",
            "notice_days",
            "assets",
            "asset_codes",
            "days_left",
            "alerted_on",
        ]
        read_only_fields = ["id", "alerted_on"]

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        organisation_id = getattr(getattr(request, "user", None), "organisation_id", None)
        fields["company"].queryset = Company.objects.filter(organisation_id=organisation_id)
        fields["assets"].child_relation.queryset = Asset.objects.filter(
            site__organisation_id=organisation_id
        )
        if isinstance(self.instance, Contract):
            fields["site"].read_only = True
        return fields

    def get_asset_codes(self, contract) -> list[str]:
        return [asset.code for asset in contract.assets.all()]

    def get_days_left(self, contract) -> int:
        return (contract.ends_on - timezone.localdate()).days


class ContractFilter(django_filters.FilterSet):
    asset = django_filters.UUIDFilter(field_name="assets")
    expiring_within = django_filters.NumberFilter(
        method="filter_expiring", label="Échéance sous N jours"
    )
    active = django_filters.BooleanFilter(method="filter_active", label="En cours")

    class Meta:
        model = Contract
        fields = ["site", "company", "contract_type"]

    def filter_expiring(self, queryset, name, value):
        today = timezone.localdate()
        return queryset.filter(
            ends_on__gte=today, ends_on__lte=today + timezone.timedelta(days=int(value))
        )

    def filter_active(self, queryset, name, value):
        today = timezone.localdate()
        current = queryset.filter(starts_on__lte=today, ends_on__gte=today)
        return current if value else queryset.exclude(pk__in=current.values("pk"))


class ContractViewSet(SiteScopedViewSet):
    """Contrats des sites lisibles ; écriture : acheteur sur le site."""

    queryset = Contract.objects.select_related("site", "company").prefetch_related("assets")
    serializer_class = ContractSerializer
    permission_map = {
        "list": VIEW,
        "retrieve": VIEW,
        "create": "purchasing.add_contract",
        "update": CHANGE,
        "partial_update": CHANGE,
        "destroy": "purchasing.delete_contract",
    }
    filterset_class = ContractFilter
    search_fields = ["code", "title", "company__name"]
    ordering_fields = ["ends_on", "code"]
    ordering = ["ends_on", "code"]

    def perform_create(self, serializer):
        data = dict(serializer.validated_data)
        assets = data.pop("assets", None)
        serializer.instance = services.save_contract(
            Contract(**data), user=self.request.user, assets=assets
        )

    def perform_update(self, serializer):
        data = dict(serializer.validated_data)
        assets = data.pop("assets", None)
        contract = serializer.instance
        for field, value in data.items():
            setattr(contract, field, value)
        serializer.instance = services.save_contract(
            contract, user=self.request.user, assets=assets
        )
