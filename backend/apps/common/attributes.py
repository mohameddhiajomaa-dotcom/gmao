"""Attributs techniques dynamiques : types, conversion et validation des valeurs (D6).

Partagés par les familles de machines (`assets`) et les familles d'articles (`inventory`). Une
définition d'attribut est un objet qui porte `code`, `data_type`, `choices` et `required`.
"""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy


class AttributeDataType(models.TextChoices):
    TEXT = "TEXT", gettext_lazy("Texte")
    NUMBER = "NUMBER", gettext_lazy("Nombre")
    BOOL = "BOOL", gettext_lazy("Oui / non")
    DATE = "DATE", gettext_lazy("Date")
    CHOICE = "CHOICE", gettext_lazy("Liste de choix")


TEXT_MAX_LENGTH = 500
TRUE_WORDS = {"true", "oui", "yes", "1", "vrai"}
FALSE_WORDS = {"false", "non", "no", "0", "faux"}


def is_absent(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _number(value):
    if isinstance(value, bool):
        raise ValueError
    try:
        number = Decimal(str(value).strip().replace(",", "."))
    except InvalidOperation:
        raise ValueError from None
    if not number.is_finite():
        raise ValueError
    return int(number) if number == number.to_integral_value() else float(number)


def _bool(value) -> bool:
    if isinstance(value, bool):
        return value
    word = str(value).strip().lower()
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    raise ValueError


def _date(value) -> str:
    if isinstance(value, date):
        return value.isoformat()
    return date.fromisoformat(str(value).strip()).isoformat()


def convert_value(data_type: str, choices, value):
    """Valeur convertie, ou `ValueError` avec le message à afficher en argument."""
    try:
        if data_type == AttributeDataType.NUMBER:
            return _number(value)
        if data_type == AttributeDataType.BOOL:
            return _bool(value)
        if data_type == AttributeDataType.DATE:
            return _date(value)
    except (ValueError, TypeError):
        messages = {
            AttributeDataType.NUMBER: _("Nombre attendu."),
            AttributeDataType.BOOL: _("Oui ou non attendu."),
            AttributeDataType.DATE: _("Date attendue (AAAA-MM-JJ)."),
        }
        raise ValueError(messages[data_type]) from None
    text = str(value).strip()
    if data_type == AttributeDataType.CHOICE and text not in choices:
        raise ValueError(_("Valeur non prévue : %(value)s.") % {"value": text})
    if len(text) > TEXT_MAX_LENGTH:
        raise ValueError(_("%(max)s caractères au plus.") % {"max": TEXT_MAX_LENGTH})
    return text


def clean_values(
    definitions: Iterable, values: dict | None, *, partial: bool = False, prefix: str = "attributes"
) -> dict:
    """Valeurs des attributs définis, converties ; une clé inconnue est ignorée.

    Les erreurs sont levées par attribut, sous la clé `<prefix>.<code>` (que l'interface
    rattache directement au champ du formulaire). Avec `partial`, un attribut obligatoire peut
    rester vide.
    """
    values = values or {}
    cleaned: dict = {}
    errors: dict[str, list[str]] = {}
    for definition in definitions:
        value = values.get(definition.code)
        if is_absent(value):
            if definition.required and not partial:
                errors[f"{prefix}.{definition.code}"] = [_("Ce champ est obligatoire.")]
            continue
        try:
            cleaned[definition.code] = convert_value(
                definition.data_type, definition.choices, value
            )
        except ValueError as error:
            errors[f"{prefix}.{definition.code}"] = [str(error)]
    if errors:
        raise ValidationError(errors)
    return cleaned


def clean_choices(data_type: str, choices) -> tuple[list[str], str | None]:
    """Choix d'un attribut nettoyés, et le message d'erreur s'il en manque."""
    if data_type != AttributeDataType.CHOICE:
        return [], None
    cleaned = [choice.strip() for choice in choices if choice.strip()]
    return cleaned, None if cleaned else _("Indiquez au moins un choix.")
