import { describe, expect, it } from "vitest";
import { countryEnumValues } from "@/lib/api/schema";
import { countryName, countryOptions, governorateName, governorateOptions } from "./geo";

describe("pays et gouvernorats", () => {
  it("affiche le nom du pays dans la langue de l'interface", () => {
    expect(countryName("TN", "fr")).toBe("Tunisie");
    expect(countryName("TN", "en")).toBe("Tunisia");
  });

  it("propose tous les pays acceptés par l'API, triés par nom", () => {
    const options = countryOptions("fr");
    expect(options).toHaveLength(countryEnumValues.length);
    expect(options.find((o) => o.value === "TN")?.label).toBe("Tunisie");
    const labels = options.map((o) => o.label);
    expect(labels).toEqual([...labels].sort(new Intl.Collator("fr").compare));
  });

  it("donne le nom des gouvernorats, triés par ordre alphabétique", () => {
    expect(governorateName("TN-53")).toBe("Mahdia");
    const labels = governorateOptions("fr").map((o) => o.label);
    expect(labels).toHaveLength(24);
    expect(labels[0]).toBe("Ariana");
    expect(labels).toContain("Sfax");
  });
});
