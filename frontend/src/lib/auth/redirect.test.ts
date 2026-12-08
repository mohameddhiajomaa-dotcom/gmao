import { describe, expect, it } from "vitest";
import { safeRedirect } from "./redirect";

describe("redirection après connexion (audit, défaut 1)", () => {
  it("garde un chemin interne", () => {
    expect(safeRedirect("/work-orders?status=OPEN")).toBe("/work-orders?status=OPEN");
  });
  it("refuse une adresse externe ou mal formée", () => {
    for (const value of [
      "//evil.example",
      "https://evil.example",
      String.raw`/\evil`,
      "javascript:x",
      "",
    ]) {
      expect(safeRedirect(value)).toBe("/");
    }
    expect(safeRedirect(undefined)).toBe("/");
  });
});
