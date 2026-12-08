import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import type { Me } from "@/lib/auth/session";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import {
  MACHINE_ID,
  REQUEST_ID,
  requesterFixture,
  URGENT_ID,
  WORK_ORDER_ID,
  WORK_TECHNICIAN_PERMISSIONS,
  workRequest,
} from "./fixtures";
import { NewRequestDialog } from "./NewRequestDialog";

const machineRow = {
  id: MACHINE_ID,
  code: "PR-400",
  name: "Presse 400 t",
  node_type: "MACHINE",
  site: SITE_SFX,
  site_code: "SFX",
  machine: null,
  location_path: [{ id: "l1", code: "A-E1", name: "Ligne E1" }],
};

function useMe(fixture: Me) {
  server.use(http.get("*/api/v1/me/", () => HttpResponse.json(fixture)));
}

describe("demandes d'intervention", () => {
  let created: Record<string, unknown>[];
  let uploads: FormData[];
  let cancelled: string[];

  beforeEach(() => {
    tokenStore.set("token");
    created = [];
    uploads = [];
    cancelled = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(requesterFixture)),
      http.get("*/api/v1/assets/", () => HttpResponse.json(page([machineRow]))),
      http.get("*/api/v1/work-requests/", ({ request }) => {
        const url = new URL(request.url);
        if (url.searchParams.get("asset")) return HttpResponse.json(page([]));
        return HttpResponse.json(
          page([
            workRequest(),
            workRequest({
              id: URGENT_ID,
              code: "DI-2026-00002",
              title: "Bruit de cognement",
              status: "REJECTED",
              rejection_reason: "Doublon de la demande précédente",
              can_cancel: false,
            }),
          ]),
        );
      }),
      http.post("*/api/v1/work-requests/", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        created.push(body);
        return HttpResponse.json(workRequest({ ...body, code: "DI-2026-00003" }), {
          status: 201,
        });
      }),
      http.post("*/api/v1/documents/", async ({ request }) => {
        uploads.push(await request.formData());
        return HttpResponse.json({ id: "d1" }, { status: 201 });
      }),
      http.post("*/api/v1/work-requests/:id/cancel/", ({ params }) => {
        cancelled.push(String(params.id));
        return HttpResponse.json(workRequest({ status: "CANCELLED", can_cancel: false }));
      }),
    );
  });

  it("envoie le symptôme observé, « Je ne sais pas » par défaut (bloc 1)", async () => {
    server.use(
      http.get("*/api/v1/lookups/", () =>
        HttpResponse.json(
          page([
            {
              id: "s-fuite",
              domain: "symptom",
              code: "FUITE",
              label_fr: "Fuite",
              label_en: "Leak",
            },
            {
              id: "s-bruit",
              domain: "symptom",
              code: "BRUIT",
              label_fr: "Bruit anormal",
              label_en: "",
            },
          ]),
        ),
      ),
    );
    const { user } = renderWithRouter("/requests");
    await user.click(await screen.findByRole("button", { name: "Nouvelle demande" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("combobox", { name: "Machine" }), "PR");
    await user.click(await within(dialog).findByRole("option", { name: /PR-400/ }));
    await user.type(within(dialog).getByLabelText("Titre"), "Huile au sol");
    expect(within(dialog).getByRole("radio", { name: "Je ne sais pas" })).toBeChecked();
    await user.click(await within(dialog).findByRole("radio", { name: "Fuite" }));
    await user.click(within(dialog).getByRole("button", { name: "Envoyer" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({ symptom: "s-fuite" });
  });

  it("crée une demande sur une machine, avec sa photo", async () => {
    const { user } = renderWithRouter("/requests");
    await user.click(await screen.findByRole("button", { name: "Nouvelle demande" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("combobox", { name: "Machine" }), "PR");
    await user.click(await within(dialog).findByRole("option", { name: /PR-400/ }));
    await user.type(within(dialog).getByLabelText("Titre"), "Fuite d'huile vérin");
    await user.selectOptions(within(dialog).getByLabelText("Urgence"), "URGENT");
    await user.click(within(dialog).getByLabelText("Arrêt de production"));
    const photo = new File(["png"], "fuite.png", { type: "image/png" });
    await user.upload(within(dialog).getByLabelText("Photo"), photo);
    await user.click(within(dialog).getByRole("button", { name: "Envoyer" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({
      asset: MACHINE_ID,
      title: "Fuite d'huile vérin",
      urgency: "URGENT",
      production_stopped: true,
      source: "WEB",
    });
    await waitFor(() => expect(uploads).toHaveLength(1));
    expect(uploads[0].get("target")).toBe(`work.workrequest:${REQUEST_ID}`);
    expect(uploads[0].get("kind")).toBe("PHOTO");
  });

  it("une DI urgente indique qui a été prévenu (règle 16)", async () => {
    server.use(
      http.post("*/api/v1/work-requests/", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json(
          workRequest({
            ...body,
            code: "DI-2026-00004",
            on_call_notice: { mode: "ON_CALL", name: "Sonia Gharbi", phone: "98 123 456" },
          }),
          { status: 201 },
        );
      }),
    );
    const { user } = renderWithRouter("/requests");
    await user.click(await screen.findByRole("button", { name: "Nouvelle demande" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("combobox", { name: "Machine" }), "PR");
    await user.click(await within(dialog).findByRole("option", { name: /PR-400/ }));
    await user.type(within(dialog).getByLabelText("Titre"), "Fuite d'huile vérin");
    await user.selectOptions(within(dialog).getByLabelText("Urgence"), "URGENT");
    await user.click(within(dialog).getByRole("button", { name: "Envoyer" }));
    expect(
      await screen.findByText("La personne d'astreinte (Sonia Gharbi, 98 123 456) a été prévenue"),
    ).toBeInTheDocument();
  });

  it("signale une demande déjà ouverte sur la machine", async () => {
    server.use(
      http.get("*/api/v1/work-requests/", ({ request }) => {
        const url = new URL(request.url);
        if (url.searchParams.get("asset"))
          return HttpResponse.json(page([workRequest({ code: "DI-2026-00007" })]));
        return HttpResponse.json(page([]));
      }),
    );
    const { user } = renderWithRouter("/requests");
    await user.click(await screen.findByRole("button", { name: "Nouvelle demande" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByRole("combobox", { name: "Machine" }), "PR");
    await user.click(await within(dialog).findByRole("option", { name: /PR-400/ }));
    expect(
      await within(dialog).findByText(/Une demande est déjà ouverte sur cette machine/),
    ).toHaveTextContent("DI-2026-00007");
  });

  it("depuis la fiche machine, la machine est préremplie (QR code)", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={queryClient}>
        <NewRequestDialog
          asset={{ id: MACHINE_ID, code: "PR-400", name: "Presse 400 t" }}
          source="QR"
          onOpenChange={() => undefined}
        />
      </QueryClientProvider>,
    );
    expect(await screen.findByText("PR-400")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Titre"), "Capot arraché");
    await user.click(screen.getByRole("button", { name: "Envoyer" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({ asset: MACHINE_ID, source: "QR", urgency: "NORMAL" });
  });

  it("« Mes demandes » rappelle qui a été prévenu (audit, défaut 112)", async () => {
    server.use(
      http.get("*/api/v1/work-requests/", () =>
        HttpResponse.json(
          page([
            workRequest({
              on_call_notice: { mode: "ON_CALL", name: "Sonia Gharbi", phone: "98 123 456" },
            }),
          ]),
        ),
      ),
    );
    renderWithRouter("/requests");
    const [card] = await screen.findAllByRole("article");
    expect(
      within(card).getByText("La personne d'astreinte (Sonia Gharbi, 98 123 456) a été prévenue"),
    ).toBeInTheDocument();
  });

  it("« Mes demandes » montre la frise, le motif d'un rejet et annule une demande", async () => {
    const { user } = renderWithRouter("/requests");
    const cards = await screen.findAllByRole("article");
    expect(cards).toHaveLength(2);
    expect(within(cards[0]).getByText("Soumise")).toBeInTheDocument();
    expect(within(cards[1]).getByText("Doublon de la demande précédente")).toBeInTheDocument();
    expect(within(cards[1]).queryByRole("button", { name: "Annuler la demande" })).toBeNull();
    await user.click(within(cards[0]).getByRole("button", { name: "Annuler la demande" }));
    await user.click(await screen.findByRole("button", { name: "Confirmer" }));
    await waitFor(() => expect(cancelled).toEqual([REQUEST_ID]));
  });
});

describe("tri des demandes", () => {
  let rejected: unknown[];
  let converted: unknown[];

  beforeEach(() => {
    tokenStore.set("token");
    rejected = [];
    converted = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/work-requests/", () =>
        HttpResponse.json(
          page([
            workRequest({
              id: URGENT_ID,
              code: "DI-2026-00002",
              title: "Presse arrêtée",
              urgency: "URGENT",
              production_stopped: true,
            }),
            workRequest(),
          ]),
        ),
      ),
      http.get("*/api/v1/work-requests/:id/similar/", () => HttpResponse.json([])),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-orders/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/lookups/", () =>
        HttpResponse.json(
          page([
            {
              id: "t1",
              domain: "wo_type",
              code: "CORR",
              label_fr: "Correctif",
              label_en: "Corrective",
              system_category: "CORRECTIVE",
              rank: 10,
              color: "",
              is_active: true,
            },
          ]),
        ),
      ),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.post("*/api/v1/work-requests/:id/reject/", async ({ request }) => {
        rejected.push(await request.json());
        return HttpResponse.json(workRequest({ status: "REJECTED" }));
      }),
      http.post("*/api/v1/work-requests/:id/convert/", async ({ request }) => {
        converted.push(await request.json());
        return HttpResponse.json({ id: WORK_ORDER_ID, code: "OT-2026-00001" }, { status: 201 });
      }),
      http.get("*/api/v1/work-orders/:id/", () =>
        HttpResponse.json({ id: WORK_ORDER_ID, code: "OT-2026-00001", title: "Presse arrêtée" }),
      ),
    );
  });

  it("classe l'urgente en premier et propose la priorité 1 à la conversion", async () => {
    const { user, router } = renderWithRouter("/requests/triage");
    const rows = await screen.findAllByRole("button", { name: /DI-2026-0000/ });
    expect(rows[0]).toHaveTextContent("Presse arrêtée");
    await user.click(rows[0]);
    await user.click(await screen.findByRole("button", { name: "Convertir en OT" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Priorité")).toHaveValue("1");
    await user.click(within(dialog).getByRole("button", { name: "Créer l'OT" }));
    await waitFor(() => expect(converted).toHaveLength(1));
    expect(converted[0]).toMatchObject({ priority: 1, title: "Presse arrêtée" });
    await waitFor(() =>
      expect(router.state.location.pathname).toBe(`/work-orders/${WORK_ORDER_ID}`),
    );
  });

  it("un rejet exige un motif", async () => {
    const { user } = renderWithRouter("/requests/triage");
    await user.click((await screen.findAllByRole("button", { name: /DI-2026-0000/ }))[1]);
    await user.click(await screen.findByRole("button", { name: "Rejeter" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Rejeter la demande" }));
    expect(await within(dialog).findByText("Indiquez le motif du rejet.")).toBeInTheDocument();
    expect(rejected).toHaveLength(0);
    await user.type(within(dialog).getByLabelText("Motif"), "Hors périmètre");
    await user.click(within(dialog).getByRole("button", { name: "Rejeter la demande" }));
    await waitFor(() => expect(rejected).toEqual([{ reason: "Hors périmètre" }]));
  });

  it("le technicien n'a pas le tri des demandes", async () => {
    useMe({
      ...meFixture,
      roles: [{ code: "technician", name: "Technicien", site_id: SITE_SFX }],
      permissions: { [SITE_SFX]: WORK_TECHNICIAN_PERMISSIONS },
    });
    renderWithRouter("/requests");
    const menu = await screen.findByRole("navigation", { name: "Navigation" });
    expect(within(menu).getByRole("link", { name: "Demandes" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Tri des demandes/ })).toBeNull();
  });
});
