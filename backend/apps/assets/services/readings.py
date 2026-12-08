"""Paramètres réels et programmes automates (lot 18.2, E71).

Un relevé se compare à la référence : la valeur de la recette active du produit choisi, sinon la
valeur de base du paramètre. Hors tolérance : notification « Alerte » aux responsables du site
(détenteurs de `assets.approve_parameterchange`) et, si le paramètre est réglé « Alerte et DI »,
une DI (urgente si le paramètre est critique), sans doublon tant qu'une DI d'écart est ouverte."""

from __future__ import annotations

import csv
import hashlib
import io
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.translation import gettext as _

from apps.assets.models import (
    ControllerProgram,
    DeviationAction,
    MachineParameter,
    ParameterReading,
    ParameterReadingSource,
    Product,
    ReadingStatus,
    Recipe,
    RecipeStatus,
)
from apps.core.rbac import users_with_perm

ALERT_PERM = "assets.approve_parameterchange"
OPEN_REQUEST = ("SUBMITTED",)


def reference_of(parameter: MachineParameter, product: Product | None):
    """(recette, nominale, min, max) : la recette active du produit, sinon la valeur de base."""
    if product is not None:
        recipe = Recipe.objects.filter(
            asset_id=parameter.asset_id, product=product, status=RecipeStatus.ACTIVE
        ).first()
        value = recipe.values.filter(parameter=parameter).first() if recipe else None
        if value is not None:
            return recipe, value.nominal_value, value.min_value, value.max_value
    return None, parameter.nominal_value, parameter.min_value, parameter.max_value


def in_tolerance(value, minimum, maximum) -> bool:
    """Les bornes sont incluses ; sans borne, jamais hors tolérance de ce côté."""
    if minimum is not None and Decimal(value) < Decimal(minimum):
        return False
    return not (maximum is not None and Decimal(value) > Decimal(maximum))


def _alert(reading: ParameterReading, user) -> None:
    from apps.core.services.notifications import notify

    parameter = reading.parameter
    asset = parameter.asset
    unit = parameter.unit.code if parameter.unit_id else ""
    notify(
        users_with_perm(ALERT_PERM, asset.site_id, asset.site.organisation_id),
        "ALERT_RAISED",
        title=_("Écart de paramètre : %(code)s · %(name)s")
        % {"code": asset.code, "name": parameter.name},
        body=_("Relevé %(value)s %(unit)s, tolérance %(min)s – %(max)s.")
        % {
            "value": reading.value.normalize(),
            "unit": unit,
            "min": "—" if reading.min_value is None else reading.min_value.normalize(),
            "max": "—" if reading.max_value is None else reading.max_value.normalize(),
        },
        link=f"/assets/{asset.pk}?tab=parameters",
    )


def _request(reading: ParameterReading, user):
    """DI d'écart, sauf si une DI d'écart de ce paramètre est encore ouverte."""
    from apps.work.services.requests import create_request

    open_one = (
        ParameterReading.objects.filter(
            parameter=reading.parameter,
            work_request__isnull=False,
            work_request__status__in=OPEN_REQUEST,
        )
        .select_related("work_request")
        .first()
    )
    if open_one is not None:
        return open_one.work_request
    parameter = reading.parameter
    return create_request(
        user=user,
        asset=parameter.asset,
        title=(_("Écart de paramètre : %(name)s") % {"name": parameter.name})[:200],
        description=_("Relevé %(value)s hors tolérance (%(min)s – %(max)s), référence %(ref)s.")
        % {
            "value": reading.value.normalize(),
            "min": "—" if reading.min_value is None else reading.min_value.normalize(),
            "max": "—" if reading.max_value is None else reading.max_value.normalize(),
            "ref": reading.reference_value.normalize(),
        },
        urgency="URGENT" if parameter.is_critical else "NORMAL",
    )


@transaction.atomic
def record_reading(
    parameter: MachineParameter,
    value,
    *,
    user,
    product: Product | None = None,
    read_at: datetime | None = None,
    source: str = ParameterReadingSource.MANUAL,
) -> ParameterReading:
    try:
        value = Decimal(str(value).replace(",", "."))
    except (InvalidOperation, ValueError):
        raise ValidationError({"value": [_("Nombre attendu.")]}) from None
    if read_at is not None and read_at > timezone.now():
        raise ValidationError({"read_at": [_("Un relevé ne peut pas être dans le futur.")]})
    recipe, nominal, minimum, maximum = reference_of(parameter, product)
    status = (
        ReadingStatus.IN_TOLERANCE
        if in_tolerance(value, minimum, maximum)
        else ReadingStatus.OUT_OF_TOLERANCE
    )
    reading = ParameterReading.objects.create(
        parameter=parameter,
        recipe=recipe,
        value=value,
        reference_value=nominal,
        min_value=minimum,
        max_value=maximum,
        read_at=read_at or timezone.now(),
        source=source,
        status=status,
        read_by=user,
        created_by=user,
        updated_by=user,
    )
    if status == ReadingStatus.OUT_OF_TOLERANCE:
        _alert(reading, user)
        if parameter.deviation_action == DeviationAction.ALERT_AND_WR and user is not None:
            reading.work_request = _request(reading, user)
            reading.save(update_fields=["work_request", "updated_at"])
    return reading


def _moment(text: str) -> datetime | None:
    text = (text or "").strip()
    if not text:
        return None
    moment = parse_datetime(text.replace(" ", "T"))
    if moment is None:
        day = parse_date(text)
        if day is None:
            raise ValueError(text)
        moment = datetime.combine(day, datetime.min.time())
    return timezone.make_aware(moment) if timezone.is_naive(moment) else moment


def import_readings(asset, content: str, *, user) -> dict:
    """CSV « code ; valeur ; date ; produit » (en-tête facultatif, « ; » ou « , ») : chaque ligne
    valide est enregistrée, chaque ligne fausse est rapportée avec son numéro."""
    sample = content[:1000]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    rows = list(csv.reader(io.StringIO(content), delimiter=delimiter))
    parameters = {row.code.upper(): row for row in MachineParameter.objects.filter(asset=asset)}
    products = {
        row.code.upper(): row
        for row in Product.objects.filter(organisation_id=asset.site.organisation_id)
    }
    created, errors = 0, []
    for number, row in enumerate(rows, start=1):
        cells = [cell.strip() for cell in row]
        if not any(cells):
            continue
        if number == 1 and cells and cells[0].lower() in {"code", "paramètre", "parametre"}:
            continue
        code = cells[0].upper() if cells else ""
        parameter = parameters.get(code)
        if parameter is None:
            errors.append(
                {"line": number, "message": _("Paramètre inconnu : %(code)s.") % {"code": code}}
            )
            continue
        product = None
        if len(cells) > 3 and cells[3]:
            product = products.get(cells[3].upper())
            if product is None:
                errors.append(
                    {
                        "line": number,
                        "message": _("Produit inconnu : %(code)s.") % {"code": cells[3]},
                    }
                )
                continue
        try:
            moment = _moment(cells[2] if len(cells) > 2 else "")
            record_reading(
                parameter,
                cells[1] if len(cells) > 1 else "",
                user=user,
                product=product,
                read_at=moment,
                source=ParameterReadingSource.CSV,
            )
            created += 1
        except ValueError:
            errors.append({"line": number, "message": _("Date illisible.")})
        except ValidationError as error:
            errors.append({"line": number, "message": " ".join(error.messages)})
    return {"created": created, "errors": errors}


# Programmes automates -------------------------------------------------------------------


def checksum(document) -> str:
    digest = hashlib.sha256()
    with document.file.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


@transaction.atomic
def save_program(program: ControllerProgram, *, user) -> ControllerProgram:
    """Nouvelle version : empreinte de la sauvegarde, et la précédente du même appareil n'est
    plus « en service »."""
    if program.backup_document_id:
        document = program.backup_document
        if document.object_id != program.asset_id:
            raise ValidationError({"backup_document": [_("Document d'une autre machine.")]})
        program.checksum_sha256 = checksum(document)
    program.author = program.author or user
    program.backed_up_at = program.backed_up_at or timezone.now()
    creating = program.pk is None or program._state.adding
    program.save()
    if creating:
        ControllerProgram.objects.filter(
            asset_id=program.asset_id,
            program_type=program.program_type,
            device__iexact=program.device,
        ).exclude(pk=program.pk).update(is_current=False)
    return program
