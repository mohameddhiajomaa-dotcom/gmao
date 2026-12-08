import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const organisation = {
  id: "0193a1b2-0000-7000-8000-0000000000bb",
  code: "DEMO",
  name: "Équipementier Démo SA",
  country: "TN",
  currency: "TND",
  timezone: "Africa/Tunis",
  default_language: "fr",
};

const shift = (id: string, code: string, label: string, start: string, end: string) => ({
  id,
  site: SITE_SFX,
  site_code: "SFX",
  code,
  label,
  start_time: start,
  end_time: end,
  paid_hours: "8.00",
});

describe("postes et horaires de l'organisation (bloc 6.1)", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/organisation/", () => HttpResponse.json(organisation)),
      http.get("*/api/v1/shift-types/", () =>
        HttpResponse.json(
          page([
            shift("s1", "M", "Matin", "06:00:00", "14:00:00"),
            shift("s2", "AM", "Après-midi", "14:00:00", "22:00:00"),
            shift("s3", "N", "Nuit", "22:00:00", "06:00:00"),
          ]),
        ),
      ),
      http.get("*/api/v1/work-calendars/", () =>
        HttpResponse.json(
          page([
            {
              id: "c1",
              site: SITE_SFX,
              site_code: "SFX",
              name: "3×8 production",
              regime: "THREE_SHIFTS",
              cycle_days: 21,
              pattern: [],
            },
          ]),
        ),
      ),
    );
  });

  it("présente les postes, la plage couverte et les régimes de chaque site", async () => {
    renderWithRouter("/administration/organisation");
    const block = await screen.findByRole("region", { name: "Usine de Sfax" });
    expect(await within(block).findByText("3 postes")).toBeInTheDocument();
    const night = within(block).getByRole("row", { name: /Nuit/ });
    expect(night).toHaveTextContent("N");
    expect(night).toHaveTextContent("22:00 – 06:00");
    expect(night).toHaveTextContent("8 h");
    expect(within(night).getByText("Poste de nuit")).toBeInTheDocument();
    expect(
      within(block).getByText("Plage couverte : 06:00 → 06:00 (+1 j), 24 h"),
    ).toBeInTheDocument();
    expect(within(block).getByText(/3×8 production · 3×8 · cycle de 21 jours/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Modifier dans Équipes et régimes" })).toHaveAttribute(
      "href",
      "/teams/schedules",
    );
  });

  it("masque la section sans droit de lecture des postes", async () => {
    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json({ ...meFixture, permissions: { "*": ["core.view_organisation"] } }),
      ),
    );
    renderWithRouter("/administration/organisation");
    expect(await screen.findByLabelText("Nom")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Postes et horaires" })).not.toBeInTheDocument();
  });
});
