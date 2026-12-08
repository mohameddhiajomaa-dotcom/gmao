"""Points de mesure des modèles de machine (lot 27.2, E82, E14) : modifiables sur un brouillon,
recopiés à la création d'une machine depuis le modèle et sur une nouvelle version."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.assets.models import TemplateStatus
from apps.common.exceptions import BusinessRuleError
from apps.monitoring.models import MeasurementPoint, TemplateMeasurementPoint
from apps.monitoring.services import points

FIELDS = (
    "code",
    "name",
    "measure_type",
    "unit",
    "alarm_low",
    "warning_low",
    "warning_high",
    "alarm_high",
    "alarm_action",
)


def _require_draft(template) -> None:
    if template.status != TemplateStatus.DRAFT:
        raise BusinessRuleError(
            _("Seul un brouillon se modifie : créez une nouvelle version."), code="not_draft"
        )


def _validate(row: TemplateMeasurementPoint) -> None:
    row.code = (row.code or "").strip().upper()
    row.name = (row.name or "").strip()
    errors = points.threshold_errors(row)
    if not row.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    if not row.name:
        errors["name"] = [_("Ce champ est obligatoire.")]
    if row.measure_type_id and (
        row.measure_type.domain != "measure_type"
        or row.measure_type.organisation_id != row.template.organisation_id
    ):
        errors["measure_type"] = [_("Type de mesure inconnu.")]
    others = TemplateMeasurementPoint.objects.filter(template=row.template, code=row.code)
    if row.code and others.exclude(pk=row.pk).exists():
        errors["code"] = [_("Ce code existe déjà sur ce modèle.")]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def add_template_point(template, *, user=None, **fields) -> TemplateMeasurementPoint:
    _require_draft(template)
    row = TemplateMeasurementPoint(template=template, created_by=user, updated_by=user, **fields)
    _validate(row)
    row.save()
    return row


@transaction.atomic
def update_template_point(row, *, user=None, **changes) -> TemplateMeasurementPoint:
    _require_draft(row.template)
    for field, value in changes.items():
        setattr(row, field, value)
    row.updated_by = user
    _validate(row)
    row.save()
    return row


@transaction.atomic
def delete_template_point(row) -> None:
    _require_draft(row.template)
    row.delete()


def instantiate_points(template, machine, created) -> None:
    """Extension de la création de machine (`assets.services.templates.instantiate`)."""
    for row in template.measurement_points.select_related("measure_type", "unit"):
        points.save_point(
            MeasurementPoint(asset=machine, **{field: getattr(row, field) for field in FIELDS}),
            user=None,
        )


def copy_template_points(source, target, user=None) -> None:
    """Extension de la nouvelle version d'un modèle."""
    for row in source.measurement_points.all():
        TemplateMeasurementPoint.objects.create(
            template=target,
            created_by=user,
            updated_by=user,
            **{field: getattr(row, field) for field in FIELDS},
        )
