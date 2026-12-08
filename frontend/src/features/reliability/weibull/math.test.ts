import { describe, expect, it } from "vitest";
import { PROBABILITY_TICKS, lineY, logTicks, plotY, reliability, reliabilityCurve } from "./math";

describe("calculs du graphique de Weibull (lot 29.2)", () => {
  it("reliability at t and probability-plot coordinates", () => {
    expect(reliability(0, 2, 1000)).toBe(1);
    expect(reliability(1000, 2, 1000)).toBeCloseTo(Math.exp(-1));
    expect(reliability(1000, 0.6, 1000)).toBeCloseTo(Math.exp(-1));
    // À t = η, F = 1 − e⁻¹ ≈ 63,2 % : la droite et le point coupent l'axe y = 0.
    expect(plotY(1 - Math.exp(-1))).toBeCloseTo(0);
    expect(lineY(1000, 2, 1000)).toBeCloseTo(0);
    expect(lineY(2000, 2, 1000)).toBeCloseTo(2 * Math.log(2));
    expect(PROBABILITY_TICKS.map((tick) => tick.f)).toContain(0.5);
    const curve = reliabilityCurve(2, 1000, 3000, 30);
    expect(curve).toHaveLength(31);
    expect(curve[0]).toEqual({ t: 0, r: 1 });
    expect(curve.every((point, index) => index === 0 || point.r < curve[index - 1].r)).toBe(true);
    expect(logTicks(140, 52783)).toEqual([200, 500, 1000, 2000, 5000, 10000, 20000, 50000]);
  });
});
