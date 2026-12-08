import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { machine, MACHINE_ID, pressFamily } from "@/features/assets/fixtures";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const doc = (id: string, kind: string, title: string) => ({
  id,
  kind,
  title,
  original_name: `${id}.pdf`,
  mime_type: "application/pdf",
  size_bytes: 2048,
  document_date: null,
  created_at: "2026-11-08T08:00:00Z",
  created_by: { id: meFixture.id, full_name: "Nadia Ben Salah" },
});

describe("documents de la machine regroupés (bloc 3.3)", () => {
  let uploads: FormData[];

  beforeEach(() => {
    tokenStore.set("token");
    uploads = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/assets/tree/", () => HttpResponse.json([])),
      http.get("*/api/v1/assets/:id/", () => HttpResponse.json(machine())),
      http.get("*/api/v1/assets/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/asset-classes/", () => HttpResponse.json(page([pressFamily]))),
      http.get("*/api/v1/asset-classes/:id/", () => HttpResponse.json(pressFamily)),
      http.get("*/api/v1/companies/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/cost-centers/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () =>
        HttpResponse.json(
          page([
            doc("d1", "MANUAL", "Notice presse"),
            doc("d2", "RISK_ASSESSMENT", "Analyse des risques PR-400"),
            doc("d3", "PLC_BACKUP", "Sauvegarde S7"),
          ]),
        ),
      ),
      http.post("*/api/v1/documents/", async ({ request }) => {
        uploads.push(await request.formData());
        return HttpResponse.json(doc("d4", "RISK_ASSESSMENT", "Analyse 2026"), { status: 201 });
      }),
    );
  });

  async function openTab() {
    const rendered = renderWithRouter(`/assets/${MACHINE_ID}`);
    await rendered.user.click(await screen.findByRole("tab", { name: "Documents" }));
    return rendered;
  }

  it("regroupe les documents par type, sans section vide", async () => {
    await openTab();
    const technical = await screen.findByRole("region", { name: "Technique" });
    expect(within(technical).getByRole("cell", { name: "Notice presse" })).toBeInTheDocument();
    const safety = screen.getByRole("region", { name: "Sécurité" });
    expect(
      within(safety).getByRole("cell", { name: "Analyse des risques PR-400" }),
    ).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: "Automate" })).getByText("Sauvegarde S7"));
    expect(screen.queryByRole("region", { name: "Autres" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Fichier")).not.toBeInTheDocument();
  });

  it("ajoute un document depuis le bouton visible, au type du groupe choisi", async () => {
    const { user } = await openTab();
    expect(await screen.findByRole("button", { name: "Ajouter un document" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ajouter un document — Sécurité" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Type")).toHaveValue("RISK_ASSESSMENT");
    await user.type(within(dialog).getByLabelText("Titre"), "Analyse 2026");
    await user.upload(
      within(dialog).getByLabelText("Fichier"),
      new File(["x"], "analyse.pdf", { type: "application/pdf" }),
    );
    await user.click(within(dialog).getByRole("button", { name: "Ajouter le document" }));
    await waitFor(() => expect(uploads).toHaveLength(1));
    expect(uploads[0]?.get("kind")).toBe("RISK_ASSESSMENT");
    expect(uploads[0]?.get("target")).toBe(`assets.asset:${MACHINE_ID}`);
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });
});
