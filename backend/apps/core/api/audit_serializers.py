from django.core.exceptions import FieldDoesNotExist
from django.db import models
from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.models import AuditLogEntry


class AuditActorSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()


class AuditChangeSerializer(serializers.Serializer):
    field = serializers.CharField()
    label = serializers.CharField()
    old = serializers.JSONField(allow_null=True)
    new = serializers.JSONField(allow_null=True)
    # Historique lisible (2026-11-16) : texte prêt à afficher (libellé d'un choix, nom de l'objet
    # lié, Oui/Non) ; `kind` dit comment mettre en forme une valeur brute (date, nombre…).
    kind = serializers.ChoiceField(choices=["text", "number", "date", "datetime", "bool", "json"])
    old_display = serializers.CharField(allow_null=True)
    new_display = serializers.CharField(allow_null=True)


NUMBER_FIELDS = (models.DecimalField, models.IntegerField, models.FloatField)


def _kind(field) -> str:
    if field is None:
        return "text"
    if isinstance(field, models.BooleanField):
        return "bool"
    if isinstance(field, models.ForeignKey) or getattr(field, "choices", None):
        return "text"
    if isinstance(field, models.DateTimeField):
        return "datetime"
    if isinstance(field, models.DateField):
        return "date"
    if isinstance(field, NUMBER_FIELDS):
        return "number"
    if isinstance(field, models.JSONField):
        return "json"
    return "text"


class _Display:
    """Valeurs lisibles d'un historique ; les objets liés sont lus une fois par réponse."""

    def __init__(self):
        self.cache: dict = {}

    def related(self, model, pk) -> str:
        key = (model, str(pk))
        if key not in self.cache:
            row = model._base_manager.filter(pk=pk).first()
            self.cache[key] = str(row) if row is not None else str(_("(supprimé)"))
        return self.cache[key]

    def value(self, field, value):
        if value is None or value == "" or value == []:
            return None
        if field is None:
            return value if isinstance(value, str) else None
        if isinstance(field, models.ForeignKey):
            return self.related(field.related_model, value)
        if isinstance(field, models.BooleanField):
            return str(_("Oui") if value else _("Non"))
        choices = dict(field.flatchoices) if getattr(field, "choices", None) else None
        base = getattr(field, "base_field", None)
        if choices is None and base is not None and getattr(base, "choices", None):
            choices = dict(base.flatchoices)
        if choices is not None:
            if isinstance(value, list):
                return ", ".join(str(choices.get(item, item)) for item in value)
            return str(choices.get(value, value))
        if _kind(field) == "text":
            if isinstance(value, list):
                return ", ".join(str(item) for item in value)
            return str(value)
        return None


class AuditLogEntrySerializer(serializers.ModelSerializer):
    target_type = serializers.SerializerMethodField()
    changes = serializers.SerializerMethodField()
    actor = AuditActorSerializer(read_only=True, allow_null=True)

    class Meta:
        model = AuditLogEntry
        fields = [
            "id",
            "timestamp",
            "action",
            "target_type",
            "object_pk",
            "object_repr",
            "changes",
            "actor",
            "remote_addr",
        ]
        read_only_fields = fields

    def get_target_type(self, entry) -> str:
        return f"{entry.content_type.app_label}.{entry.content_type.model}"

    @extend_schema_field(AuditChangeSerializer(many=True))
    def get_changes(self, entry):
        model = entry.content_type.model_class()
        rows = []
        display = self.context.setdefault("_audit_display", _Display())
        for name, values in (entry.changes or {}).items():
            try:
                field = model._meta.get_field(name) if model else None
                label = str(field.verbose_name) if field is not None else name
            except FieldDoesNotExist:
                field, label = None, name
            old, new = (values + [None, None])[:2] if isinstance(values, list) else (None, values)
            rows.append(
                {
                    "field": name,
                    "label": label,
                    "old": old,
                    "new": new,
                    "kind": _kind(field),
                    "old_display": display.value(field, old),
                    "new_display": display.value(field, new),
                }
            )
        return rows
