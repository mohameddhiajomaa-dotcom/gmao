import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const COMPANY_ID = "0193a1b2-0000-7000-8000-000000000201";
const TARGET = `core.company:${COMPANY_ID}`;
const company = {
  id: COMPANY_ID,
  code: "TI-00001",
  name: "Schuler Pressen GmbH",
  types: ["MACHINE_BUILDER"],
  tax_id: "",
  country: "DE",
  is_import: true,
  address: "",
  phone: "",
  email: "",
  website: "",
  status: "APPROVED",
  status_reason: "",
  payment_terms: "",
  currency: "EUR",
  incoterm: "",
  min_order_amount: null,
  shipping_fee: null,
  manufacturing_days: 90,
  transport_days: 12,
  customs_days: 7,
  total_lead_time_days: 109,
  created_at: "2026-11-08T08:00:00Z",
  updated_at: "2026-11-08T08:00:00Z",
};
const document = {
  id: "0193a1b2-0000-7000-8000-000000000401",
  kind: "CATALOGUE",
  title: "Catalogue 2026",
  original_name: "catalogue.pdf",
  mime_type: "application/pdf",
  size_bytes: 2048,
  document_date: null,
  created_at: "2026-11-08T08:00:00Z",
  created_by: { id: meFixture.id, full_name: "Nadia Ben Salah" },
};
const comment = (id: string, body: string, canDelete: boolean) => ({
  id,
  body,
  author: { id: meFixture.id, full_name: "Nadia Ben Salah" },
  created_at: "2026-11-08T08:00:00Z",
  can_delete: canDelete,
});

describe("documents et commentaires d'un tiers", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/companies/:id/", () => HttpResponse.json(company)),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([document]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
    );
  });

  it("liste les documents du tiers", async () => {
    const targets: (string | null)[] = [];
    server.use(
      http.get("*/api/v1/documents/", ({ request }) => {
        targets.push(new URL(request.url).searchParams.get("target"));
        return HttpResponse.json(page([document]));
      }),
    );
    const { user } = renderWithRouter(`/companies/${COMPANY_ID}`);

    await user.click(await screen.findByRole("tab", { name: "Documents" }));

    expect(await screen.findByRole("cell", { name: "Catalogue 2026" })).toBeInTheDocument();
    expect(targets).toContain(TARGET);
  });

  it("ajoute un document", async () => {
    let contentType = "";
    let kind: FormDataEntryValue | null = null;
    let target: FormDataEntryValue | null = null;
    server.use(
      http.post("*/api/v1/documents/", async ({ request }) => {
        contentType = request.headers.get("content-type") ?? "";
        const form = await request.formData();
        kind = form.get("kind");
        target = form.get("target");
        return HttpResponse.json(document, { status: 201 });
      }),
    );
    const { user } = renderWithRouter(`/companies/${COMPANY_ID}`);

    await user.click(await screen.findByRole("tab", { name: "Documents" }));
    await user.selectOptions(await screen.findByLabelText("Type"), "CATALOGUE");
    await user.type(screen.getByLabelText("Titre"), "Catalogue 2026");
    await user.upload(
      screen.getByLabelText("Fichier"),
      new File(["%PDF-1.4"], "catalogue.pdf", { type: "application/pdf" }),
    );
    await user.click(screen.getByRole("button", { name: "Ajouter le document" }));

    await waitFor(() => expect(kind).toBe("CATALOGUE"));
    expect(target).toBe(TARGET);
    expect(contentType).toContain("multipart/form-data");
  });

  it("publie un commentaire", async () => {
    let sent: unknown;
    server.use(
      http.post("*/api/v1/comments/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(comment("c1", "Délai confirmé.", true), { status: 201 });
      }),
    );
    const { user } = renderWithRouter(`/companies/${COMPANY_ID}`);

    await user.click(await screen.findByRole("tab", { name: "Commentaires" }));
    await user.type(await screen.findByLabelText("Votre commentaire"), "Délai confirmé.");
    await user.click(screen.getByRole("button", { name: "Publier" }));

    await waitFor(() => expect(sent).toEqual({ target: TARGET, body: "Délai confirmé." }));
  });

  it("ne propose la suppression que pour ses commentaires", async () => {
    server.use(
      http.get("*/api/v1/comments/", () =>
        HttpResponse.json(page([comment("c1", "Le mien", true), comment("c2", "Un autre", false)])),
      ),
    );
    const { user } = renderWithRouter(`/companies/${COMPANY_ID}`);

    await user.click(await screen.findByRole("tab", { name: "Commentaires" }));

    expect(await screen.findByText("Un autre")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Supprimer le commentaire" })).toHaveLength(1);
  });
});
