import { describe, expect, it } from "vitest";
import { footprint, fromLatLng, inside, metres, planSize, toLatLng, toPixels } from "./geometry";

describe("géométrie du plan d'usine", () => {
  it("passe des mètres (y vers le bas) aux coordonnées Leaflet et retour", () => {
    expect(toLatLng({ x: 2, y: 3 }, 50)).toEqual([47, 2]);
    expect(fromLatLng(47, 2, 50)).toEqual({ x: 2, y: 3 });
  });

  it("mesure l'image en mètres une fois calibrée, en pixels sinon", () => {
    expect(planSize({ width_px: 1600, height_px: 1000, meters_per_pixel: "0.050000" })).toEqual({
      width: 80,
      height: 50,
      unit: 0.05,
    });
    expect(planSize({ width_px: 400, height_px: 200, meters_per_pixel: null })).toEqual({
      width: 400,
      height: 200,
      unit: 1,
    });
  });

  it("refuse un point hors de l'image", () => {
    expect(inside({ x: 10, y: 10 }, { width: 80, height: 50 })).toBe(true);
    expect(inside({ x: 81, y: 10 }, { width: 80, height: 50 })).toBe(false);
    expect(inside({ x: 1, y: -1 }, { width: 80, height: 50 })).toBe(false);
  });

  it("arrondit au millimètre pour l'API", () => {
    expect(metres(2.34567)).toBe("2.346");
  });

  it("tourne l'emprise autour de son centre", () => {
    const corners = footprint({ x: 10, y: 10 }, 4, 2, 90).map((p) => ({
      x: Math.round(p.x * 100) / 100,
      y: Math.round(p.y * 100) / 100,
    }));
    expect(corners).toEqual([
      { x: 11, y: 8 },
      { x: 11, y: 12 },
      { x: 9, y: 12 },
      { x: 9, y: 8 },
    ]);
  });

  it("convertit les clics du calibrage en pixels de l'image", () => {
    expect(toPixels({ x: 150, y: 20.04 }, 1)).toEqual([150, 20]);
    expect(toPixels({ x: 5, y: 2.5 }, 0.05)).toEqual([100, 50]);
  });
});
