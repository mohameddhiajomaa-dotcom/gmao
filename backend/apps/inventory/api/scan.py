"""Étiquettes des emplacements et des articles, et résolution d'un code scanné (lot 8)."""

import re
from uuid import UUID

from django.http import Http404, HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assets.models import Asset
from apps.core.api.base import scope_queryset
from apps.core.rbac import has_perm_somewhere
from apps.inventory.models import Bin, Item, Lot, SerialUnit, Warehouse
from apps.inventory.references import normalize, normalized_expression
from apps.inventory.services import labels as services

ASSET_URL = re.compile(r"/assets/([0-9a-fA-F-]{32,36})")


def _pdf(content: bytes, prefix: str) -> HttpResponse:
    response = HttpResponse(content, content_type="application/pdf")
    filename = f"{prefix}-{timezone.localdate():%Y%m%d}.pdf"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


class BinLabelsSerializer(serializers.Serializer):
    bins = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=services.MAX_LABELS
    )


class ItemLabelsSerializer(serializers.Serializer):
    items = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=services.MAX_LABELS
    )
    warehouse = serializers.UUIDField(required=False, allow_null=True)


class BinLabelsView(APIView):
    """Planche PDF des étiquettes d'emplacements (QR « BIN:magasin:emplacement »)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=BinLabelsSerializer, responses={(200, "application/pdf"): OpenApiTypes.BINARY}
    )
    def post(self, request):
        payload = BinLabelsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        ids = list(dict.fromkeys(payload.validated_data["bins"]))
        visible = scope_queryset(Warehouse.objects.all(), request.user, "inventory.view_warehouse")
        found = (
            Bin.objects.filter(warehouse__in=visible).select_related("warehouse__site").in_bulk(ids)
        )
        if len(found) != len(ids):
            raise serializers.ValidationError({"bins": [_("Emplacement inconnu.")]})
        return _pdf(services.bin_labels_pdf([found[pk] for pk in ids]), "emplacements")


class ItemLabelsView(APIView):
    """Planche PDF des étiquettes d'articles (QR « ITEM:code »), avec leur emplacement dans un
    magasin si on le précise."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ItemLabelsSerializer, responses={(200, "application/pdf"): OpenApiTypes.BINARY}
    )
    def post(self, request):
        payload = ItemLabelsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        if not has_perm_somewhere(request.user, "inventory.view_item"):
            raise Http404
        ids = list(dict.fromkeys(payload.validated_data["items"]))
        found = (
            Item.objects.filter(organisation_id=request.user.organisation_id)
            .select_related("stock_unit")
            .in_bulk(ids)
        )
        if len(found) != len(ids):
            raise serializers.ValidationError({"items": [_("Article inconnu.")]})
        warehouse = None
        if payload.validated_data.get("warehouse"):
            visible = scope_queryset(
                Warehouse.objects.all(), request.user, "inventory.view_warehouse"
            )
            warehouse = visible.filter(pk=payload.validated_data["warehouse"]).first()
            if warehouse is None:
                raise serializers.ValidationError({"warehouse": [_("Magasin inconnu.")]})
        return _pdf(services.item_labels_pdf([found[pk] for pk in ids], warehouse), "articles")


class ScanResultSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["asset", "item", "bin", "lot", "serial"])
    id = serializers.UUIDField()
    code = serializers.CharField()
    label = serializers.CharField()
    warehouse = serializers.UUIDField(required=False, allow_null=True)
    item = serializers.UUIDField(required=False, allow_null=True)


def _found(kind, row, code, label, **extra) -> dict:
    return {"kind": kind, "id": row.pk, "code": code, "label": label, **extra}


class ScanView(APIView):
    """Résout un code scanné ou saisi : étiquette d'emplacement ou d'article, QR d'une machine
    (adresse de sa fiche), code de machine, code ou référence d'article, numéro de lot, n° de
    série (lot 20.1) ; dans les sites et le catalogue lisibles. 404 « Code inconnu. »"""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[OpenApiParameter("code", str, required=True)],
        responses=ScanResultSerializer,
    )
    def get(self, request):
        raw = (request.query_params.get("code") or "").strip()
        result = self.resolve(request.user, raw) if raw else None
        if result is None:
            raise Http404(_("Code inconnu."))
        return Response(ScanResultSerializer(result).data)

    def resolve(self, user, raw: str) -> dict | None:
        upper = raw.upper()
        if upper.startswith("BIN:"):
            return self._bin(user, upper[4:])
        if upper.startswith("ITEM:"):
            return self._item(user, raw[5:])
        if upper.startswith("SN:"):
            item_code, _sep, number = upper[3:].partition(":")
            return self._serial(user, number, item_code=item_code)
        match = ASSET_URL.search(raw)
        if match:
            return self._asset(user, pk=match.group(1))
        return (
            self._asset(user, code=raw)
            or self._item(user, raw)
            or self._lot(user, raw)
            or self._serial(user, upper)
        )

    def _serial(self, user, number: str, *, item_code: str = "") -> dict | None:
        """Unité sérialisée (lot 20.1) : étiquette `SN:<article>:<n°>` ou n° nu."""
        number = number.strip()
        if not number:
            return None
        rows = scope_queryset(
            SerialUnit.objects.filter(serial_number=number),
            user,
            "inventory.view_serialunit",
            organisation_lookup="item__organisation",
        ).select_related("item")
        if item_code:
            rows = rows.filter(item__code__iexact=item_code.strip())
        row = rows.order_by("item__code").first()
        if row is None:
            return None
        return _found(
            "serial",
            row,
            row.serial_number,
            row.item.name,
            item=row.item_id,
            warehouse=row.warehouse_id,
        )

    def _bin(self, user, text: str) -> dict | None:
        warehouse_code, _sep, bin_code = text.partition(":")
        visible = scope_queryset(Warehouse.objects.all(), user, "inventory.view_warehouse")
        row = (
            Bin.objects.filter(
                warehouse__in=visible, warehouse__code=warehouse_code.strip(), code=bin_code.strip()
            )
            .select_related("warehouse")
            .first()
        )
        if row is None:
            return None
        return _found(
            "bin",
            row,
            f"{row.warehouse.code}:{row.code}",
            row.warehouse.name,
            warehouse=row.warehouse_id,
        )

    def _asset(self, user, *, pk=None, code=None) -> dict | None:
        rows = scope_queryset(Asset.objects.all(), user, "assets.view_asset")
        if pk is not None:
            try:
                rows = rows.filter(pk=UUID(pk))
            except ValueError:
                return None
        else:
            rows = rows.filter(code__iexact=code)
        row = rows.first()
        return None if row is None else _found("asset", row, row.code, row.name)

    def _item(self, user, text: str) -> dict | None:
        if not has_perm_somewhere(user, "inventory.view_item"):
            return None
        wanted = normalize(text)
        if not wanted:
            return None
        rows = Item.objects.filter(organisation_id=user.organisation_id).annotate(
            normalized_code=normalized_expression("code")
        )
        row = (
            rows.filter(normalized_code=wanted).first()
            or rows.filter(references__normalized=wanted).first()
        )
        return None if row is None else _found("item", row, row.code, row.name, item=row.pk)

    def _lot(self, user, text: str) -> dict | None:
        if not has_perm_somewhere(user, "inventory.view_lot"):
            return None
        row = (
            Lot.objects.filter(item__organisation_id=user.organisation_id, number__iexact=text)
            .select_related("item")
            .first()
        )
        if row is None:
            return None
        return _found("lot", row, row.number, row.item.name, item=row.item_id)
