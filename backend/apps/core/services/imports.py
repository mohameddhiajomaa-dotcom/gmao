"""Lecture des fichiers d'import et traitement ligne à ligne, avec rapport d'erreurs.

Les lignes valides sont enregistrées, les lignes fausses listées (ligne, colonne, message) ;
chaque ligne est traitée dans son propre point de sauvegarde.
"""

import csv
import io
import logging
import unicodedata

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from openpyxl import load_workbook

from apps.core import importers
from apps.core.importers import RowError
from apps.core.models import ImportJob, ImportStatus

logger = logging.getLogger(__name__)


class UnreadableFileError(Exception):
    pass


def normalise(text: str) -> str:
    """Minuscules, sans accents ni espaces superflus (comparaison des en-têtes et libellés)."""
    decomposed = unicodedata.normalize("NFKD", str(text or ""))
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.lower().split())


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def read_rows(content: bytes, original_name: str) -> tuple[list[str], list[list[str]]]:
    is_xlsx = original_name.lower().endswith(".xlsx") or content[:2] == b"PK"
    try:
        if is_xlsx:
            sheet = load_workbook(io.BytesIO(content), read_only=True, data_only=True).active
            rows = [[_text(cell) for cell in row] for row in sheet.iter_rows(values_only=True)]
        else:
            try:
                text = content.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = content.decode("cp1252")
            first_line = text.splitlines()[0] if text else ""
            delimiter = ";" if first_line.count(";") >= first_line.count(",") else ","
            rows = [
                [_text(cell) for cell in row]
                for row in csv.reader(io.StringIO(text), delimiter=delimiter)
            ]
    except Exception as error:  # fichier corrompu ou d'un autre format
        raise UnreadableFileError from error
    if not rows:
        raise UnreadableFileError
    return rows[0], rows[1:]


def _finish(job: ImportJob, status: str, errors: list[dict]) -> None:
    job.status = status
    job.errors = errors
    job.finished_at = timezone.now()
    job.save(
        update_fields=["status", "errors", "rows_total", "rows_ok", "finished_at", "updated_at"]
    )


def run(job: ImportJob) -> ImportJob:
    importer = importers.get(job.resource)
    try:
        with job.file.open("rb") as handle:
            header, rows = read_rows(handle.read(), job.original_name)
    except UnreadableFileError:
        _finish(
            job, ImportStatus.FAILED, [{"row": 0, "column": "", "message": _("Fichier illisible.")}]
        )
        return job

    positions = {normalise(name): index for index, name in enumerate(header)}
    indexes: dict[str, int] = {}
    errors: list[dict] = []
    for column in importer.columns:
        index = positions.get(normalise(column.header), positions.get(normalise(column.key)))
        if index is not None:
            indexes[column.key] = index
        elif column.required:
            errors.append(
                {
                    "row": 1,
                    "column": str(column.header),
                    "message": _("Colonne obligatoire absente."),
                }
            )
    if errors:
        _finish(job, ImportStatus.FAILED, errors)
        return job

    headers = {column.key: str(column.header) for column in importer.columns}
    job.rows_total = job.rows_ok = 0
    for number, row in enumerate(rows, start=2):
        if not any(cell.strip() for cell in row):
            continue
        job.rows_total += 1
        values = {key: (row[index] if index < len(row) else "") for key, index in indexes.items()}
        try:
            for column in importer.columns:
                if column.required and not values.get(column.key):
                    raise RowError(column.key, _("Ce champ est obligatoire."))
            with transaction.atomic():
                importer.import_row(values, job=job)
        except RowError as error:
            errors.append(
                {
                    "row": number,
                    "column": headers.get(error.column, error.column),
                    "message": error.message,
                }
            )
        except ValidationError as error:
            errors.append({"row": number, "column": "", "message": " ".join(error.messages)})
        else:
            job.rows_ok += 1
    _finish(job, ImportStatus.DONE, errors)
    return job


def run_pending(job_id) -> bool:
    """Traite le job s'il est encore en attente (relancer la tâche ne réimporte pas)."""
    started = ImportJob.objects.filter(pk=job_id, status=ImportStatus.PENDING).update(
        status=ImportStatus.RUNNING
    )
    if not started:
        return False
    job = ImportJob.objects.select_related("organisation", "user").get(pk=job_id)
    try:
        run(job)
    except Exception:  # noqa: BLE001 - un job ne reste jamais « En cours » (audit, défaut 43)
        logger.exception("Import %s en échec", job_id)
        job.refresh_from_db()
        _finish(
            job,
            ImportStatus.FAILED,
            [
                *job.errors,
                {
                    "row": 0,
                    "column": "",
                    "message": _(
                        "Erreur inattendue : l'import est interrompu. Prévenez l'administrateur."
                    ),
                },
            ],
        )
    return True
