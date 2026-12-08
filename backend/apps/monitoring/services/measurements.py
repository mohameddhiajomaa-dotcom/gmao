"""Relevés des points de mesure (lot 27.1, E82) : saisie, tournée, CSV, courbes.

L'état de chaque relevé est calculé ; la dernière valeur du point n'avance qu'avec un relevé plus
récent (mise à jour conditionnelle) ; seul le relevé le plus récent du point, et de moins de 24 h,
touche aux alertes : un import d'historique ou un relevé en retard n'ouvre ni ne clôt d'alerte."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Avg, Max, Min, Q
from django.db.models.functions import Trunc
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.translation import gettext as _

from apps.monitoring.models import (
    Measurement,
    MeasurementPoint,
    MeasurementSource,
    PointStatus,
)
from apps.monitoring.services import alerts
from apps.monitoring.services.points import status_for

SKEW = timedelta(minutes=5)
ALERT_WINDOW = timedelta(hours=24)
MAX_POINTS = 500
IOT_BATCH = 500


class AlreadyRecordedError(ValidationError):
    """Un relevé existe déjà pour ce point à cet instant (rejeu)."""


def _value(raw) -> Decimal:
    try:
        value = Decimal(str(raw).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        raise ValidationError({"value": [_("Nombre attendu.")]}) from None
    if not value.is_finite():
        raise ValidationError({"value": [_("Nombre attendu.")]})
    return value


@transaction.atomic
def record(
    point: MeasurementPoint,
    value,
    *,
    user,
    measured_at: datetime | None = None,
    source: str = MeasurementSource.MANUAL,
    requester=None,
) -> Measurement:
    value = _value(value)
    now = timezone.now()
    measured_at = measured_at or now
    if measured_at > now + SKEW:
        raise ValidationError({"measured_at": [_("Un relevé ne peut pas être dans le futur.")]})
    status = status_for(point, value)
    try:
        with transaction.atomic():
            measurement = Measurement.objects.create(
                point=point,
                value=value,
                measured_at=measured_at,
                source=source,
                status=status,
                recorded_by=user,
            )
    except IntegrityError:
        raise AlreadyRecordedError(
            {"measured_at": [_("Un relevé existe déjà pour ce point à cet instant.")]}
        ) from None
    latest = (
        MeasurementPoint.objects.filter(pk=point.pk)
        .filter(Q(last_measured_at__isnull=True) | Q(last_measured_at__lte=measured_at))
        .update(last_value=value, last_status=status, last_measured_at=measured_at)
    )
    # Seul le relevé le plus récent du point mène l'alerte : un relevé arrivé en retard (CSV
    # trié à l'envers, passerelle qui rattrape) est gardé sur la courbe sans toucher à l'alerte.
    if latest and measured_at >= now - ALERT_WINDOW:
        alerts.on_measurement(
            point, measurement, requester=requester if requester is not None else user
        )
    return measurement


@transaction.atomic
def record_round(user, site, rows: list[dict]) -> list[Measurement]:
    """Tournée : un relevé par point, tous enregistrés ou aucun."""
    errors: dict[str, list[str]] = {}
    created: list[Measurement] = []
    moment = timezone.now()
    for index, row in enumerate(rows):
        point = row["point"]
        if point.site_id != site.pk:
            errors[str(index)] = [_("Ce point n'est pas sur le site de la tournée.")]
            continue
        try:
            with transaction.atomic():
                created.append(
                    record(
                        point,
                        row["value"],
                        user=user,
                        measured_at=moment,
                        source=MeasurementSource.ROUND,
                    )
                )
        except ValidationError as error:
            errors[str(index)] = error.messages
    if errors:
        transaction.set_rollback(True)
        raise ValidationError(
            {"rows": [f"{key} : {' '.join(value)}" for key, value in errors.items()]}
        )
    return created


def _moment(text: str, tz) -> datetime | None:
    text = (text or "").strip()
    if not text:
        return None
    moment = parse_datetime(text.replace(" ", "T"))
    if moment is None:
        day = parse_date(text)
        if day is None:
            raise ValueError(text)
        moment = datetime.combine(day, datetime.min.time())
    return timezone.make_aware(moment, tz) if timezone.is_naive(moment) else moment


def import_csv(site, content: str, *, user) -> dict:
    """CSV « machine ; point ; valeur ; date » (en-tête facultatif, « ; » ou « , ») : chaque
    ligne valide est enregistrée ; une ligne déjà reçue est comptée à part ; les autres sont
    rapportées avec leur numéro."""
    sample = content[:1000]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    tz = ZoneInfo(site.organisation.timezone or "Africa/Tunis")
    points = {
        (row.asset.code.upper(), row.code.upper()): row
        for row in MeasurementPoint.objects.filter(site=site).select_related("asset")
    }
    created = skipped = 0
    errors: list[dict] = []
    for number, row in enumerate(csv.reader(io.StringIO(content), delimiter=delimiter), start=1):
        cells = [cell.strip() for cell in row]
        if not any(cells):
            continue
        if number == 1 and cells[0].lower() in {"machine", "équipement", "equipement", "code"}:
            continue
        if len(cells) < 3:
            errors.append({"line": number, "message": _("Ligne incomplète.")})
            continue
        point = points.get((cells[0].upper(), cells[1].upper()))
        if point is None:
            errors.append(
                {
                    "line": number,
                    "message": _("Point inconnu : %(machine)s / %(point)s.")
                    % {"machine": cells[0], "point": cells[1]},
                }
            )
            continue
        try:
            moment = _moment(cells[3] if len(cells) > 3 else "", tz)
            with transaction.atomic():
                record(point, cells[2], user=user, measured_at=moment, source=MeasurementSource.CSV)
            created += 1
        except AlreadyRecordedError:
            skipped += 1
        except ValueError:
            errors.append({"line": number, "message": _("Date illisible.")})
        except ValidationError as error:
            errors.append({"line": number, "message": " ".join(error.messages)})
    return {"created": created, "skipped": skipped, "errors": errors}


STATUS_RANK = {PointStatus.NORMAL: 0, PointStatus.WARNING: 1, PointStatus.ALARM: 2}


def series(point: MeasurementPoint, start: datetime, end: datetime) -> dict:
    """Courbe agrégée par la base : heure (≤ 2 jours), jour (≤ 180 jours), sinon semaine ;
    500 points au plus (les plus récents)."""
    span = end - start
    bucket = (
        "hour" if span <= timedelta(days=2) else "day" if span <= timedelta(days=180) else "week"
    )
    tz = ZoneInfo(point.organisation.timezone or "Africa/Tunis")
    rows = (
        Measurement.objects.filter(point=point, measured_at__gte=start, measured_at__lte=end)
        .annotate(at=Trunc("measured_at", bucket, tzinfo=tz))
        .values("at")
        .annotate(avg=Avg("value"), min=Min("value"), max=Max("value"))
        .order_by("at")
    )
    alarms = set(
        Measurement.objects.filter(point=point, measured_at__gte=start, measured_at__lte=end)
        .exclude(status=PointStatus.NORMAL)
        .annotate(at=Trunc("measured_at", bucket, tzinfo=tz))
        .values_list("at", "status")
    )
    worst: dict = {}
    for at, status in alarms:
        if STATUS_RANK[status] > STATUS_RANK.get(worst.get(at), 0):
            worst[at] = status
    points = [
        {
            "at": row["at"],
            "avg": Decimal(row["avg"]).quantize(Decimal("0.0001")),
            "min": row["min"],
            "max": row["max"],
            "status": worst.get(row["at"], PointStatus.NORMAL),
        }
        for row in rows
    ][-MAX_POINTS:]
    return {"bucket": bucket, "points": points}


def ingest(client, rows: list[dict]) -> list[dict]:
    """Relevés d'une clé d'API (capteurs) : capteur cherché par son identifiant dans
    l'organisation de la clé ; chaque relevé dans son propre point de sauvegarde. Une DI
    d'alarme est demandée au nom de la personne qui a créé la clé."""
    tags = {row["tag"].strip() for row in rows}
    points = {
        point.external_tag: point
        for point in MeasurementPoint.objects.filter(
            organisation_id=client.organisation_id, external_tag__in=tags, is_active=True
        ).select_related("asset__site", "unit", "organisation")
    }
    requester = client.created_by
    results = []
    for index, row in enumerate(rows):
        tag = row["tag"].strip()
        point = points.get(tag)
        result = {"index": index, "tag": tag, "status": "created", "message": ""}
        if point is None:
            result.update(status="unknown", message=_("Capteur inconnu."))
        else:
            try:
                with transaction.atomic():
                    record(
                        point,
                        row["value"],
                        user=None,
                        measured_at=row["measured_at"],
                        source=MeasurementSource.API,
                        requester=requester,
                    )
            except AlreadyRecordedError:
                result.update(status="duplicate", message=_("Déjà reçu."))
            except ValidationError as error:
                result.update(status="invalid", message=" ".join(error.messages))
        results.append(result)
    return results
