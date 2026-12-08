import { describe, expect, it } from "vitest";
import {
  meFixture,
  SITE_SFX,
  SITE_SOU,
  siteAdminFixture,
  technicianFixture,
} from "@/test/fixtures";
import { hasOrgPerm, hasPerm } from "./permissions";

describe("hasPerm", () => {
  it("accorde une permission portant sur tous les sites", () => {
    expect(hasPerm(meFixture, "core.add_site", SITE_SOU)).toBe(true);
  });

  it("limite une permission au site concerné", () => {
    expect(hasPerm(technicianFixture, "core.view_site", SITE_SFX)).toBe(true);
    expect(hasPerm(technicianFixture, "core.view_site", SITE_SOU)).toBe(false);
  });

  it("sans site précisé, cherche la permission sur au moins un site", () => {
    expect(hasPerm(technicianFixture, "core.view_site")).toBe(true);
    expect(hasPerm(technicianFixture, "core.add_site")).toBe(false);
  });

  it("refuse tout sans profil et accorde tout à un super-administrateur", () => {
    expect(hasPerm(undefined, "core.view_site")).toBe(false);
    expect(hasPerm({ ...technicianFixture, is_superuser: true }, "core.add_site")).toBe(true);
  });
});

describe("permissions de l'organisation", () => {
  it("exigent un rôle valable sur tous les sites", () => {
    expect(hasOrgPerm(meFixture, "core.add_user")).toBe(true);
    expect(hasOrgPerm(siteAdminFixture, "core.add_user")).toBe(false);
    expect(hasPerm(siteAdminFixture, "core.add_user")).toBe(true);
  });
});
