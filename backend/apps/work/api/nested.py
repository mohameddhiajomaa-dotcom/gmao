"""Base des ressources d'un OT (`/work-orders/{work_order_pk}/…`) : l'OT doit être lisible
(404 sinon) ; les écritures suivent les droits qui dépendent de l'OT (403 sinon)."""

from uuid import UUID

from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated

from apps.core.rbac import has_site_perm
from apps.work.models import WorkOrder
from apps.work.permissions import can_change, can_execute

WORK_ORDER_PK = OpenApiParameter("work_order_pk", OpenApiTypes.UUID, OpenApiParameter.PATH)


@extend_schema(parameters=[WORK_ORDER_PK])
class WorkOrderChildViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    related_name = ""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if getattr(self, "swagger_fake_view", False):
            return
        work_order = self.get_work_order()
        if request.method not in SAFE_METHODS and not self.can_write(work_order):
            raise PermissionDenied

    def get_work_order(self) -> WorkOrder:
        if not hasattr(self, "_work_order"):
            try:
                pk = UUID(str(self.kwargs["work_order_pk"]))
            except ValueError:
                raise Http404 from None
            user = self.request.user
            work_order = WorkOrder.objects.select_related("site", "status").filter(pk=pk).first()
            same_organisation = work_order is not None and (
                (user.is_superuser and user.organisation_id is None)
                or work_order.organisation_id == user.organisation_id
            )
            if not same_organisation or not has_site_perm(
                user, "work.view_workorder", work_order.site_id
            ):
                raise Http404
            self._work_order = work_order
        return self._work_order

    def can_write(self, work_order: WorkOrder) -> bool:
        """Par défaut : qui peut modifier l'OT ou l'exécuter."""
        user = self.request.user
        return can_change(user, work_order) or can_execute(user, work_order)

    def get_queryset(self):
        model = self.get_serializer_class().Meta.model
        if getattr(self, "swagger_fake_view", False):
            return model.objects.none()
        return getattr(self.get_work_order(), self.related_name).all()

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if not getattr(self, "swagger_fake_view", False) and "work_order_pk" in self.kwargs:
            context["work_order"] = self.get_work_order()
        return context
