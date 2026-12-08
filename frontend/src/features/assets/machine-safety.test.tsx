import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, technicianFixture } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { machine, MACHINE_ID, pressFamily } from "./fixtures";

const GANTS = "0193a1b2-0000-7000-8000-00000000a001";
const LUNETTES = "0193a1b2-0000-7000-8000-00000000a002";
const ECRASEMENT = "0193a1b2-0000-7000-8000-00000000a003";

const profile = {
  hazards: [{ id: ECRASEMENT, label: "Écrasement" }],
  hazard_notes: "Zone de pressage",
  ppe: [{ id: GANTS, label: "Gants de protection" }],
  required_certifications: [{ id: "c1", name: "Habilitation B1V" }],
  requires_permit: false,
  permit_type: "",
  isolation_points: [
    {
      sequence: 1,
      energy_type: "ELECTRICAL",
      isolation_point: "Sectionneur Q1 armoire A12",
      instruction: "",
    },
    {
      sequence: 2,
      energy_type: "HYDRAULIC",
      isolation_point: "Vanne V3 + purge accumulateur",
      instruction: "",
    },
  ],
  can_edit: true,
  updated_at: "2026-11-17T10:00:00Z",
  updated_by_name: "Salma Mejri",
};

describe("onglet Sécurité de la fiche machine (bloc 3.1)", () => {
  let saved: Record<string, unknown>[];

  function serve(me: object, body: object) {
    saved = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(me)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/assets/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/:id/criticality-assessments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/units/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/assets/:id/safety/", () => HttpResponse.json(body)),
      http.put("*/api/v1/assets/:id/safety/", async ({ request }) => {
        saved.push((await request.json()) as Record<string, unknown>);
        return HttpResponse.json(body);
      }),
      http.get("*/api/v1/documents/", () =>
        HttpResponse.json(
          page([
            {
              id: "d1",
              kind: "RISK_ASSESSMENT",
              title: "Analyse des risques PR-400",
              file_url: "/media/ar.pdf",
              content_type: "application/pdf",
              size: 1000,
              created_at: "2026-11-01T08:00:00Z",
              created_by_name: "Salma Mejri",
            },
          ]),
        ),
      ),
      http.get("*/api/v1/lookups/", ({ request }) => {
        const domain = new URL(request.url).searchParams.get("domain");
        const rows =
          domain === "ppe"
            ? [
                {
                  id: GANTS,
                  code: "GANTS",
                  label_fr: "Gants de protection",
                  label: "Gants de protection",
                },
                {
                  id: LUNETTES,
                  code: "LUNETTES",
                  label_fr: "Lunettes de sécurité",
                  label: "Lunettes de sécurité",
                },
              ]
            : [{ id: ECRASEMENT, code: "ECRASEMENT", label_fr: "Écrasement", label: "Écrasement" }];
        return HttpResponse.json(page(rows));
      }),
      http.get("*/api/v1/certification-types/", () =>
        HttpResponse.json(page([{ id: "c1", code: "B1V", name: "Habilitation B1V" }])),
      ),
    );
  }

  async function openSafety() {
    const view = renderWithRouter(`/assets/${MACHINE_ID}`);
    await view.user.click(await screen.findByRole("tab", { name: "Sécurité" }));
    return view;
  }

  beforeEach(() => tokenStore.set("token"));

  it("affiche les risques, les EPI, les points de consignation et l'analyse des risques", async () => {
    serve(meFixture, profile);
    await openSafety();
    const points = await screen.findByRole("list", { name: "Points de consignation" });
    const items = within(points).getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Sectionneur Q1 armoire A12");
    expect(items[0]).toHaveTextContent("Électrique");
    expect(items[1]).toHaveTextContent("Vanne V3");
    expect(screen.getByText("Écrasement")).toBeInTheDocument();
    expect(screen.getByText("Gants de protection")).toBeInTheDocument();
    expect(screen.getByText("Habilitation B1V")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Analyse des risques PR-400/ })).toBeInTheDocument();
  });

  it("modifie : ajoute un point, le remonte et enregistre", async () => {
    serve(meFixture, profile);
    const { user } = await openSafety();
    await user.click(await screen.findByRole("button", { name: "Modifier" }));
    await user.click(screen.getByRole("checkbox", { name: "Lunettes de sécurité" }));
    await user.click(screen.getByRole("button", { name: "Ajouter un point" }));
    const fields = screen.getAllByLabelText("Point d'isolement");
    await user.type(fields[2], "Vanne générale 6 bar");
    await user.click(screen.getAllByRole("button", { name: "Monter" })[2]);
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0].ppe_ids).toEqual([GANTS, LUNETTES]);
    const sent = saved[0].isolation_points as { isolation_point: string }[];
    expect(sent.map((point) => point.isolation_point)).toEqual([
      "Sectionneur Q1 armoire A12",
      "Vanne générale 6 bar",
      "Vanne V3 + purge accumulateur",
    ]);
  });

  it("n'offre pas « Modifier » sans le droit", async () => {
    serve(technicianFixture, { ...profile, can_edit: false });
    await openSafety();
    await screen.findByRole("list", { name: "Points de consignation" });
    expect(screen.queryByRole("button", { name: "Modifier" })).toBeNull();
  });
});
