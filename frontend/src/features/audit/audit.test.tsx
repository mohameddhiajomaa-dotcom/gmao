import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page, SITE_SFX } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import type { AuditEntry } from "./api";

const entry: AuditEntry = {
  id: 1,
  timestamp: "2026-11-08T09:30:00Z",
  action: "UPDATE",
  target_type: "core.site",
  object_pk: SITE_SFX,
  object_repr: "SFX — Usine de Sfax",
  changes: [
    {
      field: "name",
      label: "nom",
      old: "Ancien nom",
      new: "Nouveau nom",
      kind: "text",
      old_display: "Ancien nom",
      new_display: "Nouveau nom",
    },
  ],
  actor: { id: meFixture.id, full_name: "Nadia Ben Salah" },
  remote_addr: "127.0.0.1",
};

describe("journal d'audit", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));
  });

  it("liste les entrées avec leur auteur et leurs modifications", async () => {
    server.use(http.get("*/api/v1/audit-log/", () => HttpResponse.json(page([entry]))));
    renderWithRouter("/administration/audit-log");

    expect(await screen.findByRole("cell", { name: "Nadia Ben Salah" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Modification" })).toBeInTheDocument();
    expect(screen.getByText("nom : Ancien nom → Nouveau nom")).toBeInTheDocument();
  });

  it("indique « Système » quand l'entrée n'a pas d'auteur", async () => {
    server.use(
      http.get("*/api/v1/audit-log/", () => HttpResponse.json(page([{ ...entry, actor: null }]))),
    );
    renderWithRouter("/administration/audit-log");
    expect(await screen.findByRole("cell", { name: "Système" })).toBeInTheDocument();
  });

  it("filtre par action", async () => {
    const actions: (string | null)[] = [];
    server.use(
      http.get("*/api/v1/audit-log/", ({ request }) => {
        actions.push(new URL(request.url).searchParams.get("action"));
        return HttpResponse.json(page([entry]));
      }),
    );
    const { user } = renderWithRouter("/administration/audit-log");

    await user.selectOptions(await screen.findByLabelText("Action"), "DELETE");

    await waitFor(() => expect(actions).toContain("DELETE"));
  });
});
