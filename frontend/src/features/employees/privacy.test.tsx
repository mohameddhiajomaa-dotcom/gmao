import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { employee, TECH_ID } from "./fixtures";

describe("données personnelles : export et anonymisation (lot 24.3)", () => {
  let posted: unknown[];

  beforeEach(() => {
    tokenStore.set("token");
    posted = [];
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/employees/me/", () => new HttpResponse(null, { status: 404 })),
      http.get("*/api/v1/employees/:id/history/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/employees/:id/", () =>
        HttpResponse.json(employee({ status: "INACTIVE" })),
      ),
      http.get("*/api/v1/employees/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/documents/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/comments/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/users/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/teams/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/work-requests/", () => HttpResponse.json(page([]))),
      http.post("*/api/v1/employees/:id/anonymize/", async ({ request }) => {
        posted.push(await request.json());
        return HttpResponse.json({
          id: TECH_ID,
          employee_number: "ANON-ABC123",
          full_name: "Anonyme ABC123",
          anonymized_at: "2026-11-22T10:00:00Z",
        });
      }),
    );
  });

  it("anonymise une personne inactive après avoir retapé son matricule", async () => {
    const { user } = renderWithRouter(`/employees/${TECH_ID}`);
    await user.click(await screen.findByRole("tab", { name: "Données sensibles" }));
    expect(
      await screen.findByRole("button", { name: "Exporter les données (JSON)" }),
    ).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Anonymiser" }));
    const dialog = await screen.findByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Anonymiser définitivement" });
    expect(confirm).toBeDisabled();
    await user.type(within(dialog).getByLabelText(/Retapez le matricule M0011/), "M0011");
    await user.click(confirm);
    await waitFor(() => expect(posted).toEqual([{ confirmation: "M0011" }]));
  });
});
