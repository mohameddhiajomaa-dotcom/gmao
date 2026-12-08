import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";
import { tokenStore } from "@/lib/auth/token-store";
import { meFixture, page } from "@/test/fixtures";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const notification = {
  id: "0193a1b2-0000-7000-8000-000000000301",
  event_type: "ACCESS_GRANTED",
  title: "Nouvel accès : Technicien — SFX",
  body: "",
  link: "/administration/sites",
  read_at: null,
  created_at: "2026-11-08T08:00:00Z",
};

describe("notifications", () => {
  beforeEach(() => {
    tokenStore.set("token");
    server.use(http.get("*/api/v1/me/", () => HttpResponse.json(meFixture)));
  });

  it("affiche le nombre de notifications non lues", async () => {
    server.use(
      http.get("*/api/v1/notifications/unread-count/", () => HttpResponse.json({ count: 3 })),
    );
    renderWithRouter("/");
    expect(
      await screen.findByRole("button", { name: "Notifications (3 non lues)" }),
    ).toBeInTheDocument();
  });

  it("ouvre une notification et la marque comme lue", async () => {
    let read = false;
    server.use(
      http.get("*/api/v1/notifications/unread-count/", () => HttpResponse.json({ count: 1 })),
      http.get("*/api/v1/notifications/", () => HttpResponse.json(page([notification]))),
      http.post("*/api/v1/notifications/:id/read/", () => {
        read = true;
        return HttpResponse.json({ ...notification, read_at: "2026-11-08T09:00:00Z" });
      }),
      http.get("*/api/v1/sites/", () => HttpResponse.json(page([]))),
    );
    const { user, router } = renderWithRouter("/");

    await user.click(await screen.findByRole("button", { name: "Notifications (1 non lues)" }));
    await user.click(
      await screen.findByRole("menuitem", { name: /Nouvel accès : Technicien — SFX/ }),
    );

    await waitFor(() => expect(router.state.location.pathname).toBe("/administration/sites"));
    expect(read).toBe(true);
  });

  it("marque tout comme lu", async () => {
    let called = false;
    server.use(
      http.get("*/api/v1/notifications/unread-count/", () => HttpResponse.json({ count: 1 })),
      http.get("*/api/v1/notifications/", () => HttpResponse.json(page([notification]))),
      http.post("*/api/v1/notifications/read-all/", () => {
        called = true;
        return HttpResponse.json({ updated: 1 });
      }),
    );
    const { user } = renderWithRouter("/");

    await user.click(await screen.findByRole("button", { name: "Notifications (1 non lues)" }));
    await user.click(await screen.findByRole("menuitem", { name: "Tout marquer comme lu" }));

    await waitFor(() => expect(called).toBe(true));
  });

  it("enregistre les préférences", async () => {
    let sent: unknown;
    const prefs = [{ event_type: "LOW_STOCK", label: "Stock bas", in_app: true, email: true }];
    server.use(
      http.get("*/api/v1/me/notification-preferences/", () => HttpResponse.json(prefs)),
      http.put("*/api/v1/me/notification-preferences/", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(prefs);
      }),
    );
    const { user } = renderWithRouter("/account/notifications");

    await user.click(await screen.findByRole("checkbox", { name: "Par e-mail — Stock bas" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() =>
      expect(sent).toEqual([{ event_type: "LOW_STOCK", in_app: true, email: false }]),
    );
  });
});
