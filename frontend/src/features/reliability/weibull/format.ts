import type { WeibullAnalysis } from "./api";

/** Cible d'une analyse : « PR-250 · Presse 250 t » ou « Robot de soudure · SFX ». */
export function analysisTitle(analysis: WeibullAnalysis): string {
  return analysis.asset
    ? `${analysis.asset_code} · ${analysis.asset_name}`
    : `${analysis.asset_class_name} · ${analysis.site_code}`;
}
