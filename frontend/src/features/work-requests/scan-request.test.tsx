import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import "@/lib/i18n";
import { Toaster } from "@/components/ui/sonner";
import { tokenStore } from "@/lib/auth/token-store";
import { page } from "@/test/fixtures";
import { server } from "@/test/server";
import { NewRequestDialog } from "./NewRequestDialog";

const MACHINE = "0193a1b2-0000-7000-8000-00000000d701";
const original = navigator.mediaDevices;

describe("scan du QR code dans la demande (bloc 7.1)", () => {
  let posted: Record<string, unknown>[];

  beforeEach(() => {
    tokenStore.set("token");
    posted = [];
    // Pas de caméra dans les tests : la saisie de secours (douchette) sert de lecteur.
    Object.defineProperty(navigator, "mediaDevices", { value: undefined, configurable: true });
    server.use(
      http.get("*/api/v1/lookups/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/scan/", ({ request }) => {
        const code = new URL(request.url).searchParams.get("code");
        if (code === "ITEM:MEC-ROU-00001")
          return HttpResponse.json({
            kind: "item",
            id: MACHINE,
            code: "MEC-ROU-00001",
            label: "Roulement",
          });
        if (code?.includes("/assets/") || code === "PR-400")
          return HttpResponse.json({
            kind: "asset",
            id: MACHINE,
            code: "PR-400",
            label: "Presse 400 t",
          });
        return HttpResponse.json({ detail: "Code inconnu." }, { status: 404 });
      }),
      http.post("*/api/v1/work-requests/", async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>;
        posted.push(body);
        return HttpResponse.json(
          { id: "new", code: "DI-2026-00099", on_call_notice: null },
          { status: 201 },
        );
      }),
    );
  });

  afterEach(() =>
    Object.defineProperty(navigator, "mediaDevices", { value: original, configurable: true }),
  );

  function renderDialog() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <NewRequestDialog onOpenChange={() => {}} />
        <Toaster />
      </QueryClientProvider>,
    );
    return userEvent.setup();
  }

  it("le QR d'une machine remplit la machine, affiche son nom, et la DI part en source QR", async () => {
    const user = renderDialog();
    await user.click(await screen.findByRole("button", { name: "Scanner le QR code" }));
    const scanner = await screen.findByRole("dialog", { name: "Scanner le QR code de la machine" });
    await user.type(
      within(scanner).getByLabelText("Code de la machine"),
      `https://gmao.example/assets/${MACHINE}{Enter}`,
    );
    expect(await screen.findByText("Machine reconnue : PR-400 · Presse 400 t")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Scanner le QR code de la machine" })).toBeNull(),
    );
    await user.type(screen.getByLabelText("Titre"), "Fuite d'huile");
    await user.click(screen.getByRole("button", { name: "Envoyer" }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toMatchObject({ asset: MACHINE, source: "QR" });
  });

  it("un QR d'article est refusé ; un code inconnu aussi", async () => {
    const user = renderDialog();
    await user.click(await screen.findByRole("button", { name: "Scanner le QR code" }));
    const input = await screen.findByLabelText("Code de la machine");
    await user.type(input, "ITEM:MEC-ROU-00001{Enter}");
    expect(await screen.findByText("Ce code n'est pas celui d'une machine.")).toBeInTheDocument();
    await user.type(input, "XYZ{Enter}");
    expect(
      await screen.findByText("Code inconnu : aucune machine de vos sites ne correspond."),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Machine reconnue/)).toBeNull();
  });
});
