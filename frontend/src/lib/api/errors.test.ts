import { describe, expect, it, vi } from "vitest";
import { applyFieldErrors, isApiError } from "./errors";

describe("erreurs de l'API", () => {
  it("reconnaît le format d'erreur standard", () => {
    expect(isApiError({ type: "not_found", code: "x", detail: "Introuvable", errors: {} })).toBe(
      true,
    );
    expect(isApiError("boom")).toBe(false);
  });

  it("rattache les erreurs de validation aux champs du formulaire", () => {
    const setError = vi.fn();
    const message = applyFieldErrors(
      {
        type: "validation_error",
        code: "invalid",
        detail: "Les données envoyées sont invalides.",
        errors: { code: ["Un site avec ce code existe déjà."] },
      },
      setError,
    );
    expect(setError).toHaveBeenCalledWith("code", {
      type: "server",
      message: "Un site avec ce code existe déjà.",
    });
    expect(message).toBeNull();
  });

  it("renvoie le message global pour une autre erreur", () => {
    const message = applyFieldErrors(
      { type: "permission_denied", code: "x", detail: "Accès refusé.", errors: {} },
      vi.fn(),
    );
    expect(message).toBe("Accès refusé.");
  });
});
