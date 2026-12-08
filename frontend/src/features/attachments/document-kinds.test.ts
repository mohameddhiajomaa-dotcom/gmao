import { describe, expect, it } from "vitest";
import { documentKindEnumValues } from "@/lib/api/schema";
import i18n from "@/lib/i18n";

describe("types de document", () => {
  it("chaque type a son libellé en français et en anglais (dont Photo avant/après, lot 26)", () => {
    for (const language of ["fr", "en"]) {
      const missing = documentKindEnumValues.filter(
        (kind) => !i18n.exists(`documents.kinds.${kind}`, { lng: language }),
      );
      expect(missing, language).toEqual([]);
    }
    expect(i18n.t("documents.kinds.PHOTO_BEFORE", { lng: "fr" })).toBe("Photo avant");
  });
});
