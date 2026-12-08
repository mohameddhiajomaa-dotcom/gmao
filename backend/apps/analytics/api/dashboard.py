"""Accueil par rôle (SPEC 14, E35) : disposition et données des widgets."""

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.services import dashboard
from apps.analytics.services import filters as flt
from apps.analytics.widgets import REGISTRY


class WidgetStateSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=50)
    visible = serializers.BooleanField()


class DashboardWidgetFiltersSerializer(serializers.Serializer):
    sites = serializers.ListField(child=serializers.UUIDField())
    families = serializers.ListField(child=serializers.UUIDField())
    machines = serializers.ListField(child=serializers.UUIDField())
    period = serializers.CharField(allow_blank=True)
    # « from » est un mot réservé de Python : champ déclaré par son nom dans get_fields.
    to = serializers.DateField(allow_null=True)

    def get_fields(self):
        fields = super().get_fields()
        fields["from"] = serializers.DateField(allow_null=True)
        return fields


class DashboardWidgetSerializer(WidgetStateSerializer):
    title = serializers.CharField()
    fields = serializers.ListField(child=serializers.CharField())
    filters = DashboardWidgetFiltersSerializer()


class DashboardViewRefSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    is_home = serializers.BooleanField()


class DashboardSerializer(serializers.Serializer):
    widgets = DashboardWidgetSerializer(many=True)
    views = DashboardViewRefSerializer(many=True)
    active_view = serializers.UUIDField(allow_null=True)
    role_view_hidden = serializers.BooleanField()


class RoleViewInputSerializer(serializers.Serializer):
    hidden = serializers.BooleanField()


class RoleViewView(APIView):
    """Masquer ou rétablir la vue de mon rôle (bloc 4.2, E68)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=RoleViewInputSerializer, responses=DashboardSerializer)
    def put(self, request):
        payload = RoleViewInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        # Le gestionnaire d'erreurs commun traduit la ValidationError en 400.
        dashboard.set_role_view_hidden(request.user, payload.validated_data["hidden"])
        return Response(DashboardSerializer(dashboard.dashboard_for(request.user)).data)


class LayoutInputSerializer(serializers.Serializer):
    widgets = WidgetStateSerializer(many=True)


class DashboardView(APIView):
    """Widgets de l'accueil : ceux du modèle des rôles, puis la disposition personnelle."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "arrive", OpenApiTypes.BOOL, description="Première ouverture : vue d'arrivée."
            )
        ],
        responses=DashboardSerializer,
    )
    def get(self, request):
        arrive = request.query_params.get("arrive") in ("1", "true")
        return Response(
            DashboardSerializer(dashboard.dashboard_for(request.user, arrive=arrive)).data
        )


class DashboardLayoutView(APIView):
    """Enregistre la disposition personnelle (ordre et widgets masqués) ou la retire."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=LayoutInputSerializer, responses=DashboardSerializer)
    def put(self, request):
        payload = LayoutInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        dashboard.save_layout(request.user, payload.validated_data["widgets"])
        return Response(DashboardSerializer(dashboard.dashboard_for(request.user)).data)

    @extend_schema(request=None, responses={204: None})
    def delete(self, request):
        dashboard.reset_layout(request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class WidgetItemSerializer(serializers.Serializer):
    id = serializers.UUIDField(allow_null=True)
    kind = serializers.ChoiceField(
        choices=[
            "work_order",
            "work_request",
            "asset",
            "item",
            "spare_part",
            "purchase_request",
            "purchase_order",
            "stock_count",
            "serial_unit",
            "rfq",  # lot 21.1 : fiche de la demande de prix
            "on_call_shift",
            "certification",
            "induction",  # lot 23.1 : fiche de la personne
            "employee",  # lot 19.2 : fiche de la personne
            "training",  # lot 24.1 : page Formations
            "timesheet",  # lot 24.2 : page Feuilles de temps
            "incident",  # lot 26.4 : page Incidents
            "fmea",  # lot 26.4 : fiche de l'AMDEC
            "measurement_alert",  # lot 27.1 : page Surveillance
        ]
    )
    code = serializers.CharField(allow_blank=True)
    title = serializers.CharField(allow_blank=True)
    detail = serializers.CharField(allow_blank=True)
    state = serializers.CharField(allow_blank=True)
    state_label = serializers.CharField(allow_blank=True)
    color = serializers.CharField(allow_blank=True)
    date = serializers.DateTimeField(allow_null=True)
    overdue = serializers.BooleanField()


class WidgetValueSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    value = serializers.FloatField(allow_null=True)
    unit = serializers.ChoiceField(choices=["", "h", "%", "TND"], allow_blank=True)


class WidgetDataSerializer(serializers.Serializer):
    code = serializers.CharField()
    title = serializers.CharField()
    total = serializers.IntegerField()
    items = WidgetItemSerializer(many=True)
    values = WidgetValueSerializer(many=True)


def _widget(request, code: str):
    widget = REGISTRY.get(code)
    if widget is None:
        raise NotFound
    if not widget.available(request.user):
        raise PermissionDenied
    return widget


FILTER_PARAMETERS = [
    OpenApiParameter("site", OpenApiTypes.UUID, many=True, description="Sites cochés."),
    OpenApiParameter("family", OpenApiTypes.UUID, many=True, description="Familles cochées."),
    OpenApiParameter("machine", OpenApiTypes.UUID, many=True, description="Machines cochées."),
    OpenApiParameter("period", OpenApiTypes.STR, enum=list(flt.PERIODS)),
    OpenApiParameter("from", OpenApiTypes.DATE, description="Période « dates choisies »."),
    OpenApiParameter("to", OpenApiTypes.DATE, description="Période « dates choisies »."),
]


class WidgetDataView(APIView):
    """Données d'un widget au format commun, sur le filtre de la carte (E43) ; 404 code inconnu,
    403 widget inaccessible, 400 filtre refusé (champ absent de la carte, valeur non lisible)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(parameters=FILTER_PARAMETERS, responses=WidgetDataSerializer)
    def get(self, request, code: str):
        widget = _widget(request, code)
        filters = flt.parse(request.query_params, fields=widget.fields, user=request.user)
        return Response(WidgetDataSerializer(widget.render(request.user, filters)).data)


class FilterOptionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    label = serializers.CharField()


class MachineOptionSerializer(FilterOptionSerializer):
    site = serializers.UUIDField()
    family = serializers.UUIDField(allow_null=True)


class PeriodOptionSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()


class WidgetFilterOptionsSerializer(serializers.Serializer):
    fields = serializers.ListField(child=serializers.CharField())
    sites = FilterOptionSerializer(many=True)
    families = FilterOptionSerializer(many=True)
    machines = MachineOptionSerializer(many=True)
    periods = PeriodOptionSerializer(many=True)


class WidgetFilterOptionsView(APIView):
    """Valeurs proposées dans la fenêtre « Filtre » d'une carte (sites lisibles seulement)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=WidgetFilterOptionsSerializer)
    def get(self, request, code: str):
        widget = _widget(request, code)
        payload = {"fields": list(widget.fields), **flt.options(widget.fields, user=request.user)}
        return Response(WidgetFilterOptionsSerializer(payload).data)


# Vues nommées (E43)


class DashboardViewWidgetSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=50)
    visible = serializers.BooleanField()
    filters = serializers.JSONField(required=False)


class DashboardViewInputSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, allow_blank=True)
    widgets = DashboardViewWidgetSerializer(many=True)


class DashboardViewUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, allow_blank=True, required=False)
    is_home = serializers.BooleanField(required=False)
    widgets = DashboardViewWidgetSerializer(many=True, required=False)


class ActiveViewInputSerializer(serializers.Serializer):
    view = serializers.UUIDField(allow_null=True)


class DashboardViewsView(APIView):
    """« Enregistrer sous… » : crée une vue nommée et la choisit."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=DashboardViewInputSerializer, responses={201: DashboardViewRefSerializer}
    )
    def post(self, request):
        payload = DashboardViewInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        view = dashboard.create_view(
            request.user, payload.validated_data["name"], payload.validated_data["widgets"]
        )
        return Response(
            DashboardViewRefSerializer(
                {"id": view.pk, "name": view.name, "is_home": view.is_home}
            ).data,
            status=status.HTTP_201_CREATED,
        )


class DashboardViewDetailView(APIView):
    """« Enregistrer la vue », « Renommer », « Supprimer » ; une vue d'un autre : 404."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=DashboardViewUpdateSerializer, responses=DashboardViewRefSerializer)
    def put(self, request, pk):
        view = dashboard.get_view(request.user, pk)
        payload = DashboardViewUpdateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        view = dashboard.update_view(view, **payload.validated_data)
        return Response(
            DashboardViewRefSerializer(
                {"id": view.pk, "name": view.name, "is_home": view.is_home}
            ).data
        )

    @extend_schema(request=None, responses={204: None})
    def delete(self, request, pk):
        dashboard.delete_view(dashboard.get_view(request.user, pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class ActiveViewView(APIView):
    """Choisit la vue de l'accueil (`null` : « Vue par défaut ») ; rouverte à la connexion."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=ActiveViewInputSerializer, responses=DashboardSerializer)
    def put(self, request):
        payload = ActiveViewInputSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        chosen = payload.validated_data["view"]
        view = dashboard.get_view(request.user, chosen) if chosen else None
        dashboard.activate(request.user, view)
        return Response(DashboardSerializer(dashboard.dashboard_for(request.user)).data)
