import { describe, expect, it } from "vitest";
import {
  alarmActionEnumValues,
  measurementAlertLevelEnumValues,
  measurementPointStatusEnumValues,
} from "@/lib/api/schema";
import i18n from "@/lib/i18n";

describe("libellés des valeurs de la surveillance (lot 27)", () => {
  it("états, niveaux et actions ont leur libellé en français et en anglais", () => {
    const keys = [
      ...measurementPointStatusEnumValues
        .filter((value) => value)
        .map((value) => `monitoring.status.${value}`),
      ...measurementAlertLevelEnumValues.map((value) => `monitoring.status.${value}`),
      ...alarmActionEnumValues.map((value) => `monitoring.point.actions.${value}`),
      "preventive.triggerTypes.CONDITION",
      "integrations.scopes.iot_measurements",
    ];
    for (const language of ["fr", "en"]) {
      expect(
        keys.filter((key) => !i18n.exists(key, { lng: language })),
        language,
      ).toEqual([]);
    }
  });
});
