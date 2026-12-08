"""Méthode AHP (comparaisons par paires de Saaty), critères en paramètre.

Poids = vecteur propre principal normalisé de la matrice réciproque, par puissances itérées ;
CI = (λmax − n) / (n − 1) ; CR = CI / RI(n) ; un jeu de comparaisons est cohérent si CR ≤ 0,10.
Utilisé pour classer les fournisseurs (lot 10.2) et les articles (lot 11.1)."""

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

SCALE = tuple(sorted({float(k) for k in range(1, 10)} | {1 / k for k in range(2, 10)}))
RANDOM_INDEX = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45}
MAX_CR = 0.10
TOLERANCE = 1e-10
MAX_ITERATIONS = 1000


def pairs(criteria) -> tuple[str, ...]:
    """Les paires `A:B` dans l'ordre des critères (A avant B)."""
    return tuple(
        f"{first}:{second}"
        for index, first in enumerate(criteria)
        for second in criteria[index + 1 :]
    )


def _scale_value(pair: str, value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = None
    if number is not None:
        for allowed in SCALE:
            if abs(number - allowed) < 1e-6:
                return allowed
    raise ValidationError(
        {
            "comparisons": [
                _("%(pair)s : valeur hors de l'échelle de Saaty (1/9 à 9).") % {"pair": pair}
            ]
        }
    )


def normalize(comparisons: dict | None, criteria) -> dict[str, float]:
    """Toutes les paires, valeurs ramenées à l'échelle de Saaty (paire absente : 1).

    Une paire saisie à l'envers (`B:A`) est retournée : `B:A = v` devient `A:B = 1/v`."""
    known = pairs(criteria)
    values = {}
    for pair, value in (comparisons or {}).items():
        if pair in known:
            values[pair] = _scale_value(pair, value)
            continue
        first, _sep, second = pair.partition(":")
        flipped = f"{second}:{first}"
        if flipped not in known:
            message = _("Paire inconnue : %(pair)s") % {"pair": pair}
            raise ValidationError({"comparisons": [message]})
        values[flipped] = _scale_value(flipped, 1 / _scale_value(pair, value))
    return {pair: values.get(pair, 1.0) for pair in known}


def matrix(comparisons: dict | None, criteria) -> list[list[float]]:
    """Matrice réciproque n × n, diagonale 1 ; `A:B` = importance de A par rapport à B."""
    values = normalize(comparisons, criteria)
    size = len(criteria)
    table = [[1.0] * size for _row in range(size)]
    for pair, value in values.items():
        first, second = pair.split(":")
        i, j = criteria.index(first), criteria.index(second)
        table[i][j] = value
        table[j][i] = 1 / value
    return table


def weights(table: list[list[float]]) -> tuple[list[float], float]:
    """Vecteur propre principal (somme 1) et λmax."""
    size = len(table)
    vector = [1 / size] * size
    for _iteration in range(MAX_ITERATIONS):
        product = [sum(table[i][k] * vector[k] for k in range(size)) for i in range(size)]
        total = sum(product)
        following = [value / total for value in product]
        converged = max(abs(a - b) for a, b in zip(following, vector, strict=True)) < TOLERANCE
        vector = following
        if converged:
            break
    product = [sum(table[i][k] * vector[k] for k in range(size)) for i in range(size)]
    lambda_max = sum(product[i] / vector[i] for i in range(size)) / size
    return vector, lambda_max


def consistency(table: list[list[float]], vector: list[float], lambda_max: float) -> float:
    """Ratio de cohérence CR = CI / RI (0 pour deux critères ou moins)."""
    size = len(table)
    if size <= 2:
        return 0.0
    index = (lambda_max - size) / (size - 1)
    return max(index / RANDOM_INDEX[size], 0.0)


def evaluate(comparisons: dict | None, criteria) -> dict:
    table = matrix(comparisons, criteria)
    vector, lambda_max = weights(table)
    ratio = consistency(table, vector, lambda_max)
    return {
        "weights": {code: round(value, 4) for code, value in zip(criteria, vector, strict=True)},
        "consistency_ratio": round(ratio, 4),
        "consistent": ratio <= MAX_CR,
    }
