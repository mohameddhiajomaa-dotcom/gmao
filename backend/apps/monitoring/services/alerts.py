"""Alertes de dépassement de seuil (lot 27.1, E82 ; SPEC 13).

Une seule alerte non close par point (contrainte de la base ; le point est verrouillé pendant le
calcul) : un nouveau dépassement met à jour l'alerte ouverte ; « alerte » puis « alarme »
l'aggrave. À l'ouverture et à l'aggravation : notification et crochets inscrits (préventif
conditionnel, 27.2) ; en alarme, DI automatique si le point le demande, une seule fois."""

from __future__ import annotations

import logging
from collections.abc import Callable
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.rbac import has_site_perm, users_with_perm
from apps.monitoring.models import (
    AlarmAction,
    AlertLevel,
    AlertStatus,
    Measurement,
    MeasurementAlert,
    MeasurementPoint,
    PointStatus,
)

logger = logging.getLogger(__name__)
MANAGE = "monitoring.change_measurementalert"
ADD_REQUEST = "work.add_workrequest"
Hook = Callable[[MeasurementAlert, str], None]
_hooks: list[Hook] = []


def register_hook(hook: Hook) -> None:
    """Appelé avec l'alerte et le niveau atteint, à l'ouverture et à l'aggravation."""
    if hook not in _hooks:
        _hooks.append(hook)


def unregister_hook(hook: Hook) -> None:
    if hook in _hooks:
        _hooks.remove(hook)


def _band(point: MeasurementPoint) -> tuple[Decimal | None, Decimal | None]:
    low = point.warning_low if point.warning_low is not None else point.alarm_low
    high = point.warning_high if point.warning_high is not None else point.alarm_high
    return low, high


def _excess(point: MeasurementPoint, value: Decimal) -> Decimal:
    """Écart hors de la plage normale (0 dedans) : sert à garder la valeur la plus forte."""
    low, high = _band(point)
    over = value - high if high is not None else Decimal(0)
    under = low - value if low is not None else Decimal(0)
    return max(over, under, Decimal(0))


def _notify(alert: MeasurementAlert, *, escalated: bool) -> None:
    from apps.core.services.notifications import notify

    point = alert.point
    asset = point.asset
    unit = point.unit.code if point.unit_id else ""
    title = (
        _("Alarme : %(code)s · %(name)s")
        if alert.level == AlertLevel.ALARM
        else _("Alerte : %(code)s · %(name)s")
    ) % {"code": asset.code, "name": point.name}
    notify(
        users_with_perm(MANAGE, alert.site_id, alert.organisation_id),
        "ALERT_RAISED",
        title=title,
        body=_("Relevé %(value)s %(unit)s (%(state)s).")
        % {
            "value": alert.last_value.normalize(),
            "unit": unit,
            "state": _("passée en alarme") if escalated else alert.get_level_display(),
        },
        link=f"/monitoring?alert={alert.pk}",
    )


def _request(alert: MeasurementAlert, requester) -> None:
    """DI automatique de l'alarme, une seule fois par alerte."""
    from apps.work.services.requests import create_request

    point = alert.point
    if (
        point.alarm_action != AlarmAction.ALERT_AND_WR
        or alert.work_request_id
        or alert.request_note
    ):
        return
    if requester is None or not has_site_perm(requester, ADD_REQUEST, point.site_id):
        alert.request_note = _("Aucune DI : le relevé n'a pas été fait par une personne autorisée.")
        return
    unit = point.unit.code if point.unit_id else ""
    try:
        alert.work_request = create_request(
            user=requester,
            asset=point.asset,
            title=(_("Alarme %(point)s") % {"point": point.name})[:200],
            description=_("Relevé %(value)s %(unit)s hors du seuil d'alarme (point %(code)s).")
            % {"value": alert.last_value.normalize(), "unit": unit, "code": point.code},
            urgency="URGENT" if point.asset.criticality == "A" else "NORMAL",
            source="SENSOR",
        )
    except ValidationError as error:
        alert.request_note = (_("Aucune DI : %(reason)s") % {"reason": " ".join(error.messages)})[
            :200
        ]


def on_measurement(
    point: MeasurementPoint, measurement: Measurement, *, requester
) -> MeasurementAlert | None:
    """Met à jour l'alerte du point avec un relevé récent (appelé dans sa transaction)."""
    MeasurementPoint.objects.select_for_update().filter(pk=point.pk).first()
    alert = MeasurementAlert.objects.filter(point=point).exclude(status=AlertStatus.CLOSED).first()
    value = Decimal(measurement.value)
    if measurement.status == PointStatus.NORMAL:
        if alert is not None and alert.cleared_at is None:
            alert.cleared_at = measurement.measured_at
            alert.last_value = value
            alert.save(update_fields=["cleared_at", "last_value", "updated_at"])
        return alert
    opened = escalated = False
    if alert is None:
        try:
            with transaction.atomic():
                alert = MeasurementAlert.objects.create(
                    organisation_id=point.organisation_id,
                    site_id=point.site_id,
                    point=point,
                    level=measurement.status,
                    raised_at=measurement.measured_at,
                    raised_value=value,
                    peak_value=value,
                    last_value=value,
                    escalated_at=measurement.measured_at
                    if measurement.status == AlertLevel.ALARM
                    else None,
                )
            opened = True
        except IntegrityError:  # ouverte en même temps par un autre relevé
            alert = MeasurementAlert.objects.exclude(status=AlertStatus.CLOSED).get(point=point)
    if not opened:
        alert.last_value = value
        alert.cleared_at = None
        if _excess(point, value) > _excess(point, alert.peak_value):
            alert.peak_value = value
        if measurement.status == AlertLevel.ALARM and alert.level == AlertLevel.WARNING:
            alert.level = AlertLevel.ALARM
            alert.escalated_at = measurement.measured_at
            alert.status = AlertStatus.OPEN
            escalated = True
    if alert.level == AlertLevel.ALARM:
        try:
            with transaction.atomic():
                _request(alert, requester)
        except Exception:  # la DI ne doit jamais faire perdre le relevé
            logger.exception("DI d'alarme impossible pour l'alerte %s", alert.pk)
            alert.request_note = _("Aucune DI : erreur à la création, à faire à la main.")
    alert.save()
    if opened or escalated:
        _notify(alert, escalated=escalated)
        for hook in list(_hooks):
            try:
                with transaction.atomic():
                    hook(alert, alert.level)
            except Exception:  # un crochet (préventif conditionnel) ne bloque pas le relevé
                logger.exception("Crochet d'alerte en échec pour l'alerte %s", alert.pk)
    return alert


@transaction.atomic
def acknowledge(alert: MeasurementAlert, *, user) -> MeasurementAlert:
    MeasurementAlert.objects.select_for_update().filter(pk=alert.pk).first()
    alert.refresh_from_db()
    if alert.status != AlertStatus.OPEN:
        raise BusinessRuleError(_("Seule une alerte ouverte s'acquitte."), code="not_open")
    alert.status = AlertStatus.ACKNOWLEDGED
    alert.acknowledged_by = user
    alert.acknowledged_at = timezone.now()
    alert.updated_by = user
    alert.save()
    return alert


@transaction.atomic
def close(alert: MeasurementAlert, *, user, comment: str) -> MeasurementAlert:
    MeasurementAlert.objects.select_for_update().filter(pk=alert.pk).first()
    alert.refresh_from_db()
    if alert.status == AlertStatus.CLOSED:
        raise BusinessRuleError(_("Cette alerte est déjà close."), code="closed")
    comment = (comment or "").strip()
    if not comment:
        raise ValidationError({"comment": [_("Indiquez ce qui a été fait ou constaté.")]})
    alert.status = AlertStatus.CLOSED
    alert.closed_by = user
    alert.closed_at = timezone.now()
    alert.close_comment = comment
    alert.updated_by = user
    alert.save()
    return alert
