import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, siteAdminFixture } from "@/test/fixtures";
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
const wo = {
  id: "0193a1b2-0000-7000-8000-000000000101",
  object_type: "WO",
  object_label: "Ordre de travail",
  site: null,
  scope_key: "",
  pattern: "OT-{YYYY}-{SEQ:5}",
  reset_policy: "YEARLY",
  next_value: 1,
  preview: "OT-2026-00001",
};

describe("organisation et numérotation", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/organisation/", () => HttpResponse.json(organisation)),
      http.get("*/api/v1/shift-types/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-calendars/", () => HttpResponse.json(page([]))),
    );
  });

  it("enregistre la devise et le fuseau de l'organisation", async () => {
    let sent: unknown;
    server.use(
      http.patch("*/api/v1/organisation/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ ...organisation, ...(sent as object) });
      }),
    );
    const { user } = renderWithRouter("/administration/organisation");

    const currency = await screen.findByLabelText("Devise");
    await user.clear(currency);
    await user.type(currency, "EUR");
    await user.clear(screen.getByLabelText("Fuseau horaire"));
    await user.type(screen.getByLabelText("Fuseau horaire"), "Europe/Paris");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(sent).toMatchObject({ currency: "EUR", timezone: "Europe/Paris" }));
  });

  it("présente les paramètres en lecture seule sans droit de modification", async () => {
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(siteAdminFixture)));
    renderWithRouter("/administration/organisation");
    expect(await screen.findByLabelText("Devise")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Enregistrer" })).not.toBeInTheDocument();
  });

  it("modifie un modèle de numérotation et affiche le nouvel aperçu", async () => {
    let current = wo;
    let sent: unknown;
    server.use(
      http.get("*/api/v1/numbering-sequences/", () => HttpResponse.json(page([current]))),
      http.patch("*/api/v1/numbering-sequences/:id/", async ({ request }) => {
        sent = await request.json();
        current = { ...current, ...(sent as object), preview: "MNT-26-0001" };
        return HttpResponse.json(current);
      }),
    );
    const { user } = renderWithRouter("/administration/numbering");

    expect(await screen.findByRole("cell", { name: "OT-2026-00001" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Modifier" }));
    const pattern = screen.getByLabelText("Modèle");
    await user.clear(pattern);
    await user.click(pattern);
    await user.paste("MNT-{YY}-{SEQ:4}");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByRole("cell", { name: "MNT-26-0001" })).toBeInTheDocument();
    expect(sent).toMatchObject({ pattern: "MNT-{YY}-{SEQ:4}" });
  });

  it("affiche sous le champ l'erreur de modèle renvoyée par l'API", async () => {
    const message = "Le modèle doit contenir exactement un compteur {SEQ:n}.";
    server.use(
      http.get("*/api/v1/numbering-sequences/", () => HttpResponse.json(page([wo]))),
      http.patch("*/api/v1/numbering-sequences/:id/", () =>
        HttpResponse.json(
          {
            type: "validation_error",
            code: "invalid",
            detail: "x",
            errors: { pattern: [message] },
          },
          { status: 400 },
        ),
      ),
    );
    const { user } = renderWithRouter("/administration/numbering");

    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    await user.clear(screen.getByLabelText("Modèle"));
    await user.click(screen.getByLabelText("Modèle"));
    await user.paste("OT-{YYYY}");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByText(message)).toBeInTheDocument();
  });
});
