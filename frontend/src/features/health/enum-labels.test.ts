import { describe, expect, it } from "vitest";
import { bandEnumValues } from "@/lib/api/schema";
import i18n from "@/lib/i18n";
import { CAP_REASONS } from "./api";

describe("libellés de la santé des machines (lot 28)", () => {
  it("bandes, plafonds, menu et onglet ont leur libellé en français et en anglais", () => {
    const keys = [
      ...bandEnumValues.map((value) => `health.bands.${value}`),
      ...CAP_REASONS.map((value) => `health.caps.${value}`),
      "nav.health",
      "assets.tabs.health",
      "floorPlans.health",
    ];
    for (const language of ["fr", "en"]) {
      expect(
        keys.filter((key) => !i18n.exists(key, { lng: language })),
        language,
      ).toEqual([]);
    }
  });
});
