import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { machine, MACHINE_ID, pressFamily } from "@/features/assets/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { setCurrentSite } from "@/lib/current-site";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const METER_ID = "0193a1b2-0000-7000-8000-000000000b01";

const meter = (overrides = {}) => ({
  id: METER_ID,
  asset: MACHINE_ID,
  asset_code: "PR-400",
  code: "H",
  name: "Heures de marche",
  meter_type: "RUNNING_HOURS",
  unit: "h",
  current_value: "12450.0",
  last_reading_at: "2026-11-16T12:00:00+01:00",
  avg_daily_usage: "15.5",
  can_record: true,
  ...overrides,
});

describe("compteurs", () => {
  let readings: unknown[];
  let reject: boolean;

  beforeEach(() => {
    readings = [];
    reject = false;
    tokenStore.set("token");
    setCurrentSite(null);
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/meters/", () => HttpResponse.json(page([meter()]))),
      http.get("*/api/v1/meters/:id/readings/", () =>
        HttpResponse.json([
          {
            id: 2,
            value: "12450.0",
            delta: "110.0",
            read_at: "2026-11-16T12:00:00+01:00",
            is_reset: false,
            source: "MANUAL",
            work_order: null,
            created_by_name: "Amine Mansour",
          },
        ]),
      ),
      http.post("*/api/v1/meters/:id/readings/", async ({ request }) => {
        const body = (await request.json()) as object;
        readings.push(body);
        if (reject) {
          return HttpResponse.json(
            {
              type: "validation_error",
              code: "invalid",
              detail: "Données invalides.",
              errors: { value: ["La valeur est inférieure au dernier relevé (12450.0)."] },
            },
            { status: 400 },
          );
        }
        return HttpResponse.json({ id: 3, ...body, delta: "50.0" }, { status: 201 });
      }),
      http.get("*/api/v1/assets/:id/component-life/", () =>
        HttpResponse.json([
          {
            id: "c1",
            code: "PR-400-M1",
            name: "Moteur principal",
            expected_life_value: "1000.0",
            expected_life_unit: "HOURS",
            usage_since_install: "930.0",
            life_pct: 93,
            threshold: 90,
            alert: true,
            installed_on: "2026-01-05",
          },
        ]),
      ),
    );
  });

  async function openTab() {
    const result = renderWithRouter(`/assets/${MACHINE_ID}`);
    await result.user.click(await screen.findByRole("tab", { name: "Compteurs" }));
    return result;
  }

  it("liste les compteurs, les relevés et la durée de vie des composants", async () => {
    await openTab();
    const meters = await screen.findByRole("table", { name: "Compteurs" });
    const row = within(meters).getByRole("row", { name: /Heures de marche/ });
    expect(row).toHaveTextContent("12 450");
    expect(row).toHaveTextContent("15,5 h / jour");
    const history = await screen.findByRole("table", { name: "Relevés · H" });
    expect(within(history).getByText("+110")).toBeInTheDocument();
    const life = screen.getByRole("table", { name: "Durée de vie des composants" });
    const component = within(life).getByRole("row", { name: /PR-400-M1/ });
    expect(component).toHaveTextContent("93 %");
    expect(within(component).getByText("Fin de vie proche")).toBeInTheDocument();
  });

  it("saisit un relevé et affiche le refus d'une valeur plus basse", async () => {
    const { user } = await openTab();
    await user.click(await screen.findByRole("button", { name: "Saisir un relevé · H" }));
    let dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Valeur"), "12500");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(readings).toHaveLength(1));
    expect(readings[0]).toMatchObject({ value: "12500", is_reset: false });
    reject = true;
    await user.click(await screen.findByRole("button", { name: "Saisir un relevé · H" }));
    dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Valeur"), "100");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    expect(await within(dialog).findByText(/inférieure au dernier relevé/)).toBeInTheDocument();
  });

  it("sans le droit de saisir, pas de bouton", async () => {
    server.use(
      http.get("*/api/v1/meters/", () => HttpResponse.json(page([meter({ can_record: false })]))),
    );
    await openTab();
    await screen.findByRole("table", { name: "Compteurs" });
    expect(screen.queryByRole("button", { name: "Saisir un relevé · H" })).toBeNull();
  });
});
