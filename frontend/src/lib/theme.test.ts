import { afterEach, describe, expect, it, vi } from "vitest";

describe("thème « système » (audit, défaut 6)", () => {
  afterEach(() => vi.resetModules());

  it("suit le changement de thème de l'OS en direct", async () => {
    let dark = false;
    const listeners: (() => void)[] = [];
    vi.stubGlobal("matchMedia", (query: string) => ({
      get matches() {
        return dark;
      },
      media: query,
      addEventListener: (_type: string, listener: () => void) => listeners.push(listener),
      removeEventListener: () => undefined,
    }));
    localStorage.removeItem("gmao.theme");
    const theme = await import("./theme");
    theme.applyStoredTheme();
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    dark = true;
    listeners.forEach((listener) => listener());
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    vi.unstubAllGlobals();
  });
});
