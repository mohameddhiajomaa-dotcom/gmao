"""Désignation normalisée d'un article : nom + caractéristiques clés (SPEC 10.1).

Gabarit de la sous-famille (sinon celui de la famille), dont chaque `{code}` prend la valeur
de l'attribut ; `{name}` prend le nom de la sous-famille. Sans gabarit : le nom de la
sous-famille suivi des valeurs des attributs « dans la désignation », dans l'ordre des rangs.
"""

import re

from apps.common.attributes import AttributeDataType, convert_value, is_absent
from apps.inventory.models import ItemCategory

TOKEN = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
NAME_KEY = "name"  # `{name}` : nom de la sous-famille


def tokens(template: str) -> list[str]:
    return TOKEN.findall(template or "")


def template_of(category: ItemCategory) -> str:
    if category.designation_template:
        return category.designation_template
    if category.parent_id is not None:
        return category.parent.designation_template
    return ""


def _format(definition, value) -> str:
    if is_absent(value):
        return ""
    if definition is not None and definition.data_type == AttributeDataType.BOOL:
        return definition.label if value is True else ""
    if isinstance(value, float):
        return format(value, "g").replace(".", ",")
    return str(value).strip()


def build(category: ItemCategory, attributes: dict | None) -> str:
    from apps.inventory.services.categories import effective_attributes

    attributes = attributes or {}
    definitions = {definition.code: definition for definition in effective_attributes(category)}
    template = template_of(category)
    if template:

        def replace(match: re.Match) -> str:
            code = match.group(1)
            if code == NAME_KEY:
                return category.name
            return _format(definitions.get(code), attributes.get(code))

        text = TOKEN.sub(replace, template)
    else:
        parts = [category.name] + [
            _format(definition, attributes.get(code))
            for code, definition in definitions.items()
            if definition.in_designation
        ]
        text = " ".join(parts)
    return " ".join(text.split())


def preview(category: ItemCategory, raw: dict | None) -> str:
    """Désignation proposée pendant la saisie : une valeur encore invalide est ignorée."""
    from apps.inventory.services.categories import effective_attributes

    raw = raw or {}
    values: dict = {}
    for definition in effective_attributes(category):
        value = raw.get(definition.code)
        if is_absent(value):
            continue
        try:
            values[definition.code] = convert_value(definition.data_type, definition.choices, value)
        except ValueError:
            continue
    return build(category, values)
