import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

describe("jours fériés", () => {
  let fixed: unknown[];

  beforeEach(() => {
    fixed = [];
    tokenStore.set("token");
    server.use(
      http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)),
      http.get("*/api/v1/sites/", () => HttpResponse.json(page([]))),
      http.get("*/api/v1/holidays/", () =>
        HttpResponse.json(
          page([
            {
              id: "h1",
              country: "TN",
              site: null,
              site_code: null,
              day: "2026-03-20",
              name: "Fête de l'Indépendance",
            },
          ]),
        ),
      ),
      http.post("*/api/v1/holidays/fixed/", async ({ request }) => {
        fixed.push(await request.json());
        return HttpResponse.json([], { status: 201 });
      }),
    );
  });

  it("liste les jours fériés et pré-remplit les fêtes fixes de l'année affichée", async () => {
    const { user } = renderWithRouter("/administration/holidays");
    expect(await screen.findByText("Fête de l'Indépendance")).toBeInTheDocument();
    const year = Number(screen.getByTestId("holiday-year").textContent);
    await user.click(screen.getByRole("button", { name: "Pré-remplir les fêtes fixes" }));
    await waitFor(() => expect(fixed).toEqual([{ country: "TN", year }]));
  });
});
