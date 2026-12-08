import django_filters
from rest_framework import serializers

from apps.core.api.base import OrganisationScopedViewSet
from apps.core.models import Site
from apps.people.models import Department, Employee, JobTitle, Trade
from apps.people.services import organisation as services


def organisation_filter(queryset, user, lookup="organisation_id"):
    if user.is_superuser and user.organisation_id is None:
        return queryset
    return queryset.filter(**{lookup: user.organisation_id})


class DepartmentSerializer(serializers.ModelSerializer):
    site_code = serializers.CharField(source="site.code", read_only=True, allow_null=True)
    head_name = serializers.CharField(source="head.full_name", read_only=True, allow_null=True)
    employee_count = serializers.SerializerMethodField()

    class Meta:
        model = Department
        fields = [
            "id",
            "site",
            "site_code",
            "parent",
            "code",
            "name",
            "head",
            "head_name",
            "employee_count",
        ]
        read_only_fields = ["id"]
        validators = []  # doublon de code contrôlé par le service, sur son champ

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            fields["site"].queryset = organisation_filter(Site.objects.all(), user)
            fields["parent"].queryset = organisation_filter(Department.objects.all(), user)
            fields["head"].queryset = organisation_filter(Employee.objects.all(), user)
        else:  # génération du schéma
            fields["site"].queryset = Site.objects.none()
            fields["parent"].queryset = Department.objects.none()
            fields["head"].queryset = Employee.objects.none()
        return fields

    def get_employee_count(self, department: Department) -> int:
        return department.employees.filter(deleted_at__isnull=True).count()


class JobTitleSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobTitle
        fields = ["id", "code", "name", "default_category"]
        read_only_fields = ["id"]
        validators = []


class TradeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Trade
        fields = ["id", "code", "name"]
        read_only_fields = ["id"]
        validators = []


def _permissions(model: str) -> dict[str, str]:
    view = f"people.view_{model}"
    change = f"people.change_{model}"
    return {
        "list": view,
        "retrieve": view,
        "create": f"people.add_{model}",
        "update": change,
        "partial_update": change,
        "destroy": f"people.delete_{model}",
    }


class _ReferenceViewSet(OrganisationScopedViewSet):
    """Référentiel de l'organisation : création et modification par le service du modèle."""

    save = staticmethod(lambda instance, *, actor=None: instance)
    remove = staticmethod(lambda instance, *, actor=None: None)
    search_fields = ["code", "name"]
    ordering = ["code"]

    def perform_create(self, serializer):
        instance = serializer.Meta.model(
            organisation_id=self.get_organisation_id(), **serializer.validated_data
        )
        serializer.instance = self.save(instance, actor=self.request.user)

    def perform_update(self, serializer):
        instance = serializer.instance
        for field, value in serializer.validated_data.items():
            setattr(instance, field, value)
        self.save(instance, actor=self.request.user)

    def perform_destroy(self, instance):
        self.remove(instance, actor=self.request.user)


class DepartmentFilter(django_filters.FilterSet):
    class Meta:
        model = Department
        fields = ["site", "parent"]


class DepartmentViewSet(_ReferenceViewSet):
    """Services de l'organisation, en arbre (parent)."""

    queryset = Department.objects.select_related("site", "parent", "head")
    serializer_class = DepartmentSerializer
    permission_map = _permissions("department")
    filterset_class = DepartmentFilter
    save = staticmethod(services.save_department)
    remove = staticmethod(services.delete_department)


class JobTitleViewSet(_ReferenceViewSet):
    """Fonctions (postes), avec leur catégorie d'emploi par défaut."""

    queryset = JobTitle.objects.all()
    serializer_class = JobTitleSerializer
    permission_map = _permissions("jobtitle")
    save = staticmethod(services.save_job_title)
    remove = staticmethod(services.delete_job_title)


class TradeViewSet(_ReferenceViewSet):
    """Métiers : mécanique, électricité, automatisme, utilités…"""

    queryset = Trade.objects.all()
    serializer_class = TradeSerializer
    permission_map = _permissions("trade")
    save = staticmethod(services.save_trade)
    remove = staticmethod(services.delete_trade)
