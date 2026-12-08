/**
 * Coordonnées du plan d'usine (lot 19.1). L'API travaille en mètres depuis le coin haut-gauche
 * de l'image (y vers le bas) ; Leaflet `CRS.Simple` place l'origine en bas à gauche (lat vers le
 * haut). Avant calibrage, l'unité est le pixel.
 */

export type Point = { x: number; y: number };
export type LatLngTuple = [number, number];

/** Taille de l'image dans l'unité de la carte (mètres si calibré, sinon pixels). */
export function planSize(plan: {
  width_px?: number | null;
  height_px?: number | null;
  meters_per_pixel?: string | null;
}): { width: number; height: number; unit: number } {
  const unit = plan.meters_per_pixel ? Number(plan.meters_per_pixel) : 1;
  return {
    width: (plan.width_px ?? 0) * unit,
    height: (plan.height_px ?? 0) * unit,
    unit,
  };
}

export function toLatLng(point: Point, height: number): LatLngTuple {
  return [height - point.y, point.x];
}

export function fromLatLng(lat: number, lng: number, height: number): Point {
  return { x: lng, y: height - lat };
}

/** Vrai si le point est sur l'image. */
export function inside(point: Point, size: { width: number; height: number }): boolean {
  return point.x >= 0 && point.y >= 0 && point.x <= size.width && point.y <= size.height;
}

/** Arrondi au millimètre, en texte pour l'API (décimaux). */
export function metres(value: number): string {
  return (Math.round(value * 1000) / 1000).toFixed(3);
}

/** Coins d'une emprise rectangulaire (largeur × profondeur) tournée autour de son centre. */
export function footprint(
  center: Point,
  width: number,
  depth: number,
  rotationDeg: number,
): Point[] {
  const angle = (rotationDeg * Math.PI) / 180;
  const cos = Math.cos(angle);
  const sin = Math.sin(angle);
  const halves: Array<[number, number]> = [
    [-width / 2, -depth / 2],
    [width / 2, -depth / 2],
    [width / 2, depth / 2],
    [-width / 2, depth / 2],
  ];
  // y vers le bas : une rotation positive tourne dans le sens horaire à l'écran.
  return halves.map(([dx, dy]) => ({
    x: center.x + dx * cos - dy * sin,
    y: center.y + dx * sin + dy * cos,
  }));
}

/** Points du calibrage en pixels de l'image (l'API les attend ainsi). */
export function toPixels(point: Point, unit: number): number[] {
  return [Math.round((point.x / unit) * 10) / 10, Math.round((point.y / unit) * 10) / 10];
}

/** Couleur d'une machine selon son statut (SPEC 4.3). */
export const STATUS_COLORS: Record<string, string> = {
  IN_SERVICE: "#16a34a",
  BROKEN_DOWN: "#dc2626",
  IN_MAINTENANCE: "#f59e0b",
  STOPPED: "#6b7280",
  DECOMMISSIONED: "#374151",
};

export const ZONE_COLORS: Record<string, string> = {
  WORKSHOP: "#2563eb",
  LINE: "#0d9488",
  DANGER: "#dc2626",
  ATEX: "#f59e0b",
  STORAGE: "#7c3aed",
  OTHER: "#64748b",
};
