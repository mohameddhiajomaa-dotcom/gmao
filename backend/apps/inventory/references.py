"""Normalisation d'une référence : « 6205-2RS », « 6205 2rs » et « 62052RS » se valent."""

import re

from django.db.models import F, Value
from django.db.models.functions import Replace, Upper

SEPARATORS = (" ", "-", ".", "/", "_")
_SEPARATORS = re.compile(r"[\s\-./_]+")


def normalize(text: str) -> str:
    return _SEPARATORS.sub("", text or "").upper()


def normalized_expression(field: str):
    """Même normalisation, en SQL (pour comparer un code d'article sans la stocker)."""
    expression = Upper(F(field))
    for separator in SEPARATORS:
        expression = Replace(expression, Value(separator), Value(""))
    return expression
