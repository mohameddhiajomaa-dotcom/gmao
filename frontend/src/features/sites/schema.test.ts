import { describe, expect, it } from "vitest";
import i18n from "@/lib/i18n";
import { makeSiteSchema, toFormValues, toSiteInput } from "./schema";

const schema = makeSiteSchema(i18n.t);

describe("formulaire de site", () => {
  it("accepte un site minimal et met le code en majuscules", () => {
    const values = schema.parse({ ...toFormValues(), code: "sfx", name: "Usine de Sfax" });
    expect(toSiteInput(values)).toMatchObject({ code: "SFX", latitude: null, longitude: null });
  });

  it("refuse une latitude hors limites", () => {
    const result = schema.safeParse({ ...toFormValues(), code: "A", name: "A", latitude: "120" });
    expect(result.success).toBe(false);
  });

  it("refuse un code avec des caractères interdits", () => {
    const result = schema.safeParse({ ...toFormValues(), code: "A B", name: "A" });
    expect(result.success).toBe(false);
  });
});

describe("gouvernorat", () => {
  it("est envoyé pour un site en Tunisie", () => {
    const values = {
      ...toFormValues(),
      code: "MAH",
      name: "Mahdia",
      governorate: "TN-53" as const,
    };
    expect(toSiteInput(schema.parse(values))).toMatchObject({
      country: "TN",
      governorate: "TN-53",
    });
  });

  it("est vidé pour un site hors de Tunisie", () => {
    const values = {
      ...toFormValues(),
      code: "LYO",
      name: "Lyon",
      country: "FR" as const,
      governorate: "TN-61" as const,
    };
    expect(toSiteInput(schema.parse(values)).governorate).toBe("");
  });
});
