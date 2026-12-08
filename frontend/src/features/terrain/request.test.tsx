import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { MACHINE, TECH } from "./fixtures";
import { openTerrainDb } from "./offline/db";
import { cleanupTerrain, queued, renderTerrain } from "./test-utils";

describe("Application terrain : nouvelle DI (lot 26.3)", () => {
  afterEach(cleanupTerrain);

  it("enregistre la DI et sa photo sur le téléphone, visible en attente", async () => {
    const { user, router } = await renderTerrain(`/terrain/request?asset=${MACHINE}`);
    expect(await screen.findByLabelText("Machine")).toHaveValue(MACHINE);
    await user.click(screen.getByRole("button", { name: "Enregistrer la demande" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Choisissez la machine");
    await user.type(screen.getByLabelText("Ce qui se passe"), "Bruit anormal au démarrage");
    await user.selectOptions(screen.getByLabelText("Urgence"), "URGENT");
    await user.click(screen.getByLabelText("La production est arrêtée"));
    await user.upload(
      screen.getByLabelText("Photos"),
      new File([new Uint8Array([4, 5])], "bruit.jpg", { type: "image/jpeg" }),
    );
    await user.click(screen.getByRole("button", { name: "Enregistrer la demande" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/terrain"));
    const pending = await screen.findByRole("region", { name: "Mes DI en attente d'envoi" });
    expect(within(pending).getByText("Bruit anormal au démarrage")).toBeInTheDocument();
    const [request] = await queued("request.create");
    expect(request.payload).toMatchObject({
      asset: MACHINE,
      title: "Bruit anormal au démarrage",
      urgency: "URGENT",
      production_stopped: true,
    });
    expect(request.payload.id).toBe(request.entity);
    const [photo] = await openTerrainDb(TECH.id).photos.toArray();
    expect([photo.target, photo.targetId, photo.phase]).toEqual([
      "work_request",
      request.entity,
      null,
    ]);
  });
});
