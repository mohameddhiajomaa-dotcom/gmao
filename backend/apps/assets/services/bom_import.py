"""Import de la liste de pièces du constructeur (SPEC 10.2) : aperçu, puis validation.

L'aperçu lit le fichier (Excel ou CSV), reconnaît les colonnes et rapproche chaque ligne d'un
article (code, sinon n'importe quelle référence) sans rien écrire. La validation reçoit les
lignes résolues (article existant ou article à créer) et écrit tout, ou rien.
"""

import io
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from openpyxl import Workbook

from apps.assets.models import Asset, BomLine, BomSource
from apps.assets.services import bom
from apps.assets.services.assets import root_machine
from apps.core.models import UnitOfMeasure
from apps.core.services.imports import UnreadableFileError, normalise, read_rows
from apps.inventory.models import Item, ItemCategory, ReferenceType
from apps.inventory.references import normalize, normalized_expression
from apps.inventory.services import items as item_services
from apps.inventory.services import references as reference_services

MAX_ROWS = 500
MAX_CANDIDATES = 5
# En-têtes reconnus, après `normalise` (minuscules, sans accents) et sans point final.
HEADERS = {
    "position_ref": {"repere", "rep", "pos", "position", "item"},
    "reference": {"reference", "ref", "part number", "part no", "code", "numero de piece"},
    "designation": {"designation", "description", "libelle"},
    "quantity": {"quantite", "qte", "qty", "nombre", "quantity"},
}
REQUIRED = {"reference": "Référence", "quantity": "Quantité"}
EXAMPLE_HEADERS = ["Repère", "Référence", "Désignation", "Quantité"]
CREATE_FIELDS = {"category", "stock_unit", "name", "code"}


def write_sheet(headers: list[str], rows: list[list[str]]) -> bytes:
    """Classeur Excel d'une feuille (exemple fourni à l'utilisateur, tests)."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Pièces"
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def example_content() -> bytes:
    """Liste d'exemple pour la presse PR-400 (Schuler), dont une référence inconnue."""
    return write_sheet(
        EXAMPLE_HEADERS,
        [
            ["A-12", "0815-4471", "Roulement de bielle", "4"],
            ["A-13", "6206-2RSH", "Roulement d'arbre", "2"],
            ["B-01", "SCH-M-15-2231", "Moteur de graissage 15 kW", "1"],
            ["C-04", "6205-2RSR", "Roulement de galet", "2"],
            ["D-07", "SCH-V-80-118", "Vérin d'éjecteur Ø80", "1"],
            ["E-02", "2911 0122 00", "Filtre séparateur d'huile", "1"],
        ],
    )


def read_upload(upload) -> tuple[list[str], list[list[str]]]:
    try:
        return read_rows(upload.read(), getattr(upload, "name", ""))
    except UnreadableFileError:
        raise ValidationError(
            {"file": [_("Fichier illisible : Excel (.xlsx) ou CSV attendu.")]}
        ) from None


def _columns(headers: list[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for index, header in enumerate(headers):
        key = normalise(header).rstrip(".:").strip()
        for field, names in HEADERS.items():
            if key in names and field not in found:
                found[field] = index
    missing = [label for field, label in REQUIRED.items() if field not in found]
    if missing:
        raise ValidationError(
            {"file": [_("Colonnes introuvables : %(columns)s.") % {"columns": ", ".join(missing)}]}
        )
    return found


def parse_quantity(raw) -> Decimal | None:
    text = str(raw or "").replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() and value > 0 else None


def _summary(item: Item) -> dict:
    return {"id": item.pk, "code": item.code, "name": item.name}


def _matches(organisation_id, wanted: str) -> tuple[list[Item], str | None]:
    if not wanted:
        return [], None
    base = Item.objects.filter(organisation_id=organisation_id).annotate(
        normalized_code=normalized_expression("code")
    )
    by_code = list(base.filter(normalized_code=wanted)[:MAX_CANDIDATES])
    if by_code:
        return by_code, "CODE"
    by_reference = list(
        base.filter(references__normalized=wanted).distinct().order_by("code")[:MAX_CANDIDATES]
    )
    return by_reference, "REFERENCE" if by_reference else None


def preview(asset: Asset, upload) -> dict:
    bom.ensure_editable(asset)
    headers, raw_rows = read_upload(upload)
    columns = _columns(headers)

    def cell(row, field):
        index = columns.get(field)
        return row[index].strip() if index is not None and index < len(row) else ""

    numbered = [(number, row) for number, row in enumerate(raw_rows, start=2) if any(row)]
    if len(numbered) > MAX_ROWS:
        raise ValidationError({"file": [_("Le fichier dépasse 500 lignes.")]})
    organisation_id = asset.site.organisation_id
    rows = []
    summary = {"matched": 0, "ambiguous": 0, "unknown": 0, "errors": 0}
    for number, row in numbered:
        reference = cell(row, "reference")
        position = cell(row, "position_ref")
        quantity = parse_quantity(cell(row, "quantity"))
        found, matched_by = _matches(organisation_id, normalize(reference))
        errors = []
        if not reference:
            errors.append(_("Référence manquante."))
        if quantity is None:
            errors.append(_("Quantité invalide."))
        if errors:
            status = "ERROR"
        elif len(found) == 1:
            status = "MATCHED"
        elif found:
            status = "AMBIGUOUS"
        else:
            status = "UNKNOWN"
        item = found[0] if len(found) == 1 else None
        in_bom = (
            bool(item)
            and BomLine.objects.filter(
                asset=asset, item=item, position_ref__iexact=position
            ).exists()
        )
        summary[
            {"MATCHED": "matched", "AMBIGUOUS": "ambiguous", "UNKNOWN": "unknown"}.get(
                status, "errors"
            )
        ] += 1
        rows.append(
            {
                "row": number,
                "position_ref": position,
                "reference": reference,
                "designation": cell(row, "designation"),
                "quantity": quantity,
                "status": status,
                "item": _summary(item) if item else None,
                "candidates": [_summary(candidate) for candidate in found]
                if len(found) > 1
                else [],
                "matched_by": matched_by if found else None,
                "in_bom": in_bom,
                "errors": errors,
            }
        )
    return {"rows": rows, "summary": summary}


def _add_builder_reference(item: Item, reference: str, company, user) -> None:
    """La référence du constructeur rejoint l'article (si ce n'est pas déjà son code)."""
    wanted = normalize(reference)
    if not wanted or wanted == normalize(item.code):
        return
    exists = item.references.filter(
        reference_type=ReferenceType.MACHINE_BUILDER, company=company, normalized=wanted
    ).exists()
    if not exists:
        reference_services.add_reference(
            item,
            reference_type=ReferenceType.MACHINE_BUILDER,
            reference=reference,
            company=company,
            user=user,
        )


def _in_organisation(model, organisation, value):
    """Objet de l'organisation désigné par son identifiant (ou déjà chargé), sinon `None`."""
    pk = getattr(value, "pk", value)
    if not pk:
        return None
    return model.objects.filter(organisation=organisation, pk=pk).first()


@transaction.atomic
def confirm(asset: Asset, rows: list[dict], *, user, add_references: bool = True) -> dict:
    """Lignes résolues : `item` (existant) ou `create` (category, stock_unit, name). Tout ou rien :
    les erreurs sont rapportées sous `rows.<index>.<champ>`. Avec `add_references`, la
    référence du constructeur rejoint l'article (écriture dans le catalogue, E24)."""
    bom.ensure_editable(asset)
    organisation = asset.site.organisation
    builder = root_machine(asset).manufacturer
    counts = {"created_items": 0, "added_lines": 0, "updated_lines": 0}
    errors: dict[str, list[str]] = {}
    for index, row in enumerate(rows):
        prefix = f"rows.{index}"
        quantity = parse_quantity(row.get("quantity"))
        if quantity is None:
            errors[f"{prefix}.quantity"] = [_("Quantité invalide.")]
            continue
        try:
            if row.get("create"):
                spec = row["create"]
                category = _in_organisation(ItemCategory, organisation, spec.get("category"))
                unit = _in_organisation(UnitOfMeasure, organisation, spec.get("stock_unit"))
                if category is None or unit is None:
                    raise ValidationError(
                        {"category" if category is None else "stock_unit": [_("Valeur inconnue.")]}
                    )
                item = item_services.create_item(
                    organisation=organisation,
                    category=category,
                    stock_unit=unit,
                    name=spec.get("name", ""),
                    user=user,
                )
                counts["created_items"] += 1
            else:
                item = _in_organisation(Item, organisation, row.get("item"))
                if item is None:
                    raise ValidationError({"item": [_("Choisissez un article du catalogue.")]})
            if add_references:
                _add_builder_reference(item, row.get("reference", ""), builder, user)
            position = (row.get("position_ref") or "").strip()
            existing = BomLine.objects.filter(
                asset=asset, item=item, position_ref__iexact=position
            ).first()
            if existing is not None:
                bom.update_line(existing, installed_quantity=quantity, user=user)
                counts["updated_lines"] += 1
            else:
                bom.add_line(
                    asset,
                    item=item,
                    installed_quantity=quantity,
                    position_ref=position,
                    source=BomSource.IMPORT,
                    user=user,
                )
                counts["added_lines"] += 1
        except ValidationError as error:
            for field, messages in error.message_dict.items():
                # Erreurs de l'article à créer sous `create.`, les autres sous la ligne.
                area = (
                    f"{prefix}.create" if row.get("create") and field in CREATE_FIELDS else prefix
                )
                errors[f"{area}.{field}"] = messages
    if errors:
        raise ValidationError(errors)
    return counts
