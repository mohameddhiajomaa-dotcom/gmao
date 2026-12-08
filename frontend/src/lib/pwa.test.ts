import { beforeEach, describe, expect, it, vi } from "vitest";

const toast = vi.hoisted(() => Object.assign(vi.fn(), { success: vi.fn() }));
vi.mock("sonner", () => ({ toast }));

import { registerPwa } from "./pwa";

describe("PWA (lot 26.2)", () => {
  beforeEach(() => {
    toast.mockClear();
    toast.success.mockClear();
  });

  it("propose de recharger quand une nouvelle version est prête", async () => {
    const update = vi.fn(async () => {});
    let options: { onNeedRefresh?: () => void; onOfflineReady?: () => void } = {};
    registerPwa((given) => {
      options = given;
      return update;
    });
    options.onNeedRefresh?.();
    expect(toast).toHaveBeenCalledWith(
      "Nouvelle version disponible",
      expect.objectContaining({ action: expect.objectContaining({ label: "Recharger" }) }),
    );
    const [, settings] = toast.mock.calls[0] as [string, { action: { onClick: () => void } }];
    settings.action.onClick();
    expect(update).toHaveBeenCalledWith(true);
  });

  it("annonce que l'application fonctionne hors-ligne", () => {
    let options: { onOfflineReady?: () => void } = {};
    registerPwa((given) => {
      options = given;
      return async () => {};
    });
    options.onOfflineReady?.();
    expect(toast.success).toHaveBeenCalledWith("L'application fonctionne aussi hors-ligne");
  });
});
