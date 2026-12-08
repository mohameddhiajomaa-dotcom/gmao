import { QueryClient } from "@tanstack/react-query";
import { createMemoryHistory, createRouter } from "@tanstack/react-router";
import { describe, expect, it } from "vitest";
import i18n from "@/lib/i18n";
import { routeTree } from "@/router";
import { meFixture, technicianFixture } from "@/test/fixtures";
import { allPages, locate, MODULES, visibleModules } from "./modules";

/** Écrans hors des modules : connexion, mot de passe, préférences du compte. */
const OUTSIDE = ["/login", "/password-reset", "/password-reset/confirm", "/account/notifications"];

const where = (path: string) => locate(path, MODULES);

describe("modules du menu (refonte 1)", () => {
  it("each page belongs to exactly one module", () => {
    const paths = allPages(MODULES).map((page) => page.to);
    expect(paths.filter((path, index) => paths.indexOf(path) !== index)).toEqual([]);
  });

  it("every app route is reached from a module", () => {
    const router = createRouter({
      routeTree,
      context: { queryClient: new QueryClient() },
      history: createMemoryHistory(),
    });
    const orphans = Object.keys(router.routesByPath)
      .map((path) => (path.length > 1 ? path.replace(/\/$/, "") : path))
      .filter((path) => path && !OUTSIDE.includes(path))
      .map((path) => path.replace(/\$[A-Za-z]+/g, "x"))
      .filter((path) => where(path) === null);
    expect(orphans).toEqual([]);
  });

  it("longest prefix wins", () => {
    expect(where("/stock/movements")?.page.to).toBe("/stock/movements");
    expect(where("/stock")?.page.to).toBe("/stock");
    expect(where("/teams/schedules")?.page.to).toBe("/teams/schedules");
    expect(where("/teams")?.page.to).toBe("/teams");
    expect(where("/assets/abc")?.module.id).toBe("machines");
    expect(where("/health")?.module.id).toBe("machines");
    expect(where("/sites-map")?.module.id).toBe("sites");
    expect(where("/floor-plans")?.module.id).toBe("sites");
    expect(where("/")?.module.id).toBe("home");
    expect(where("/purchasing/scoring")?.page.to).toBe("/purchasing/supplier-ranking");
    expect(where("/stock/serial-units/abc")?.page.to).toBe("/stock/rotables");
    expect(where("/stock/classification/weights")?.page.to).toBe("/stock/classification");
    expect(where("/requests/triage")?.page.to).toBe("/requests/triage");
    expect(where("/nowhere")).toBeNull();
  });

  it("visible modules follow permissions", () => {
    const technician = visibleModules(technicianFixture).map((module) => module.id);
    expect(technician).not.toContain("administration");
    expect(technician).not.toContain("purchasing");
    expect(visibleModules(meFixture).map((module) => module.id)).toEqual([
      "home",
      "mySpace",
      "interventions",
      "preventive",
      "machines",
      "sites",
      "reliability",
      "stock",
      "purchasing",
      "people",
      "steering",
      "administration",
    ]);
  });

  it("module labels exist in fr and en", () => {
    const keys = [
      ...MODULES.map((module) => module.labelKey),
      ...allPages(MODULES).map((page) => page.labelKey),
      ...["access", "reference", "assets", "work"].map((group) => `nav.adminGroups.${group}`),
    ];
    for (const language of ["fr", "en"]) {
      expect(
        keys.filter((key) => !i18n.exists(key, { lng: language })),
        language,
      ).toEqual([]);
    }
  });
});
