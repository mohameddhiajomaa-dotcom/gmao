import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { WORK_TECHNICIAN_PERMISSIONS } from "@/features/work-requests/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const MEC = "0193a1b2-0000-7000-8000-000000001101";
const VIB = "0193a1b2-0000-7000-8000-000000001102";
const codes = [
  {
    id: MEC,
    parent: null,
    level: "CLASS",
    code: "MEC",
    label_fr: "Mécanique",
    label_en: "Mechanical",
    label: "Mécanique",
    asset_classes: [],
    is_active: true,
    children_count: 1,
  },
  {
    id: VIB,
    parent: MEC,
    level: "PROBLEM",
    code: "MEC-VIB",
    label_fr: "Vibrations anormales",
    label_en: "",
    label: "Vibrations anormales",
    asset_classes: [],
    is_active: true,
    children_count: 0,
  },
];

describe("codes de défaillance", () => {
  let posted: unknown[];
  let patched: unknown[];

  beforeEach(() => {
    tokenStore.set("token");
    posted = [];
    patched = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/failure-codes/", () => HttpResponse.json(page(codes))),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([]))),
      http.post("*/api/v1/failure-codes/", async ({ request }) => {
        const body = await request.json();
        posted.push(body);
        return HttpResponse.json({ ...codes[1], id: "new", ...(body as object) }, { status: 201 });
      }),
      http.patch("*/api/v1/failure-codes/:id/", async ({ request }) => {
        const body = await request.json();
        patched.push(body);
        return HttpResponse.json({ ...codes[1], ...(body as object) });
      }),
    );
  });

  it("ajoute un problème sous une classe", async () => {
    const { user } = renderWithRouter("/administration/failure-codes");
    await user.click(await screen.findByRole("button", { name: "Actions · MEC" }));
    await user.click(await screen.findByRole("menuitem", { name: "Ajouter un problème" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "MEC-BRU");
    await user.type(within(dialog).getByLabelText("Libellé (français)"), "Bruit anormal");
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toMatchObject({ parent: MEC, code: "MEC-BRU", label_fr: "Bruit anormal" });
  });

  it("enregistre les synonymes d'un mode (bloc 1)", async () => {
    const { user } = renderWithRouter("/administration/failure-codes");
    await user.click(await screen.findByRole("button", { name: "Actions · MEC-VIB" }));
    await user.click(await screen.findByRole("menuitem", { name: "Modifier" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(
      within(dialog).getByLabelText("Synonymes (un par ligne)"),
      "Vibration{enter}Ça vibre",
    );
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
    await waitFor(() => expect(patched).toHaveLength(1));
    expect(patched[0]).toMatchObject({ synonyms: ["Vibration", "Ça vibre"] });
  });

  it("désactive un code", async () => {
    const { user } = renderWithRouter("/administration/failure-codes");
    await user.click(await screen.findByRole("button", { name: "Actions · MEC-VIB" }));
    await user.click(await screen.findByRole("menuitem", { name: "Désactiver" }));
    await waitFor(() => expect(patched).toEqual([{ is_active: false }]));
  });

  it("recherche par synonyme et inactifs masqués (bloc 5.3)", async () => {
    server.use(
      http.get("*/api/v1/failure-codes/", () =>
        HttpResponse.json(
          page([
            codes[0],
            { ...codes[1], synonyms: ["Ça vibre", "Tremblement"] },
            {
              ...codes[1],
              id: "old",
              code: "MEC-OLD",
              label: "Ancien code",
              label_fr: "Ancien code",
              is_active: false,
            },
          ]),
        ),
      ),
    );
    const { user } = renderWithRouter("/administration/failure-codes");
    expect(await screen.findByRole("treeitem", { name: /MEC-VIB/ })).toBeInTheDocument();
    expect(screen.queryByRole("treeitem", { name: /MEC-OLD/ })).toBeNull();
    await user.click(screen.getByRole("button", { name: /Afficher les inactifs/ }));
    expect(screen.getByRole("treeitem", { name: /MEC-OLD/ })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Chercher un code ou un synonyme"), "tremblement");
    expect(screen.getByRole("treeitem", { name: /MEC-VIB/ })).toBeInTheDocument();
    expect(screen.getByRole("treeitem", { name: /MEC · Mécanique/ })).toBeInTheDocument();
    expect(screen.queryByRole("treeitem", { name: /MEC-OLD/ })).toBeNull();
  });

  it("le technicien n'a pas l'entrée du menu", async () => {
    server.use(
      http.get("*/api/v1/me/", () =>
        HttpResponse.json({
          ...meFixture,
          roles: [{ code: "technician", name: "Technicien", site_id: SITE_SFX }],
          permissions: { [SITE_SFX]: [...WORK_TECHNICIAN_PERMISSIONS, "work.view_failurecode"] },
        }),
      ),
      http.get("*/api/v1/work-orders/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-order-statuses/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
    );
    renderWithRouter("/work-orders");
    const menu = await screen.findByRole("navigation", { name: "Navigation" });
    expect(within(menu).getByRole("link", { name: "Ordres de travail" })).toBeInTheDocument();
    expect(within(menu).queryByRole("button", { name: /^Administration/ })).toBeNull();
    expect(screen.queryByRole("link", { name: "Codes de défaillance" })).toBeNull();
  });
});
