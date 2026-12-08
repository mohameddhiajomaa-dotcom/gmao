import type { Band, Fmea } from "./api";

export const BAND_TONE: Record<Band, string> = {
  OK: "bg-emerald-100 text-emerald-900",
  WATCH: "bg-amber-100 text-amber-900",
  CRITICAL: "bg-red-100 text-red-900",
  "": "bg-slate-100 text-slate-500",
};

export function fmeaTarget(fmea: Fmea): string {
  return fmea.is_generic
    ? `${fmea.asset_class_code ?? ""} · ${fmea.asset_class_name ?? ""}`
    : `${fmea.asset_code ?? ""} · ${fmea.asset_name ?? ""}`;
}
