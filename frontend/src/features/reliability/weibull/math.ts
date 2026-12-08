/** Calculs du graphique de Weibull (lot 29.2) : fiabilité R(t) = exp(−(t / η)^β) et papier de
 *  Weibull (x = ln t, y = ln(−ln(1 − F))), sur lequel la loi est une droite de pente β. */

export function reliability(t: number, beta: number, eta: number): number {
  return t <= 0 ? 1 : Math.exp(-Math.pow(t / eta, beta));
}

/** Ordonnée du papier de Weibull pour une proportion défaillante F (0 < F < 1). */
export function plotY(f: number): number {
  return Math.log(-Math.log(1 - f));
}

/** Ordonnée de la droite de la loi au temps t : β (ln t − ln η). */
export function lineY(t: number, beta: number, eta: number): number {
  return beta * (Math.log(t) - Math.log(eta));
}

/** Graduations de l'axe des proportions défaillantes (en % sur l'axe). */
export const PROBABILITY_TICKS = [0.01, 0.05, 0.1, 0.2, 0.5, 0.9, 0.99].map((f) => ({
  f,
  y: plotY(f),
}));

export function reliabilityCurve(beta: number, eta: number, maxT: number, steps = 40) {
  return Array.from({ length: steps + 1 }, (_, index) => {
    const t = (maxT * index) / steps;
    return { t, r: reliability(t, beta, eta) };
  });
}

/** Graduations d'un axe logarithmique : 1, 2 et 5 × 10ⁿ comprises entre `low` et `high`. */
export function logTicks(low: number, high: number): number[] {
  const ticks: number[] = [];
  for (let power = Math.floor(Math.log10(low)); power <= Math.ceil(Math.log10(high)); power++) {
    for (const step of [1, 2, 5]) {
      const value = step * 10 ** power;
      if (value >= low && value <= high) ticks.push(value);
    }
  }
  return ticks;
}
