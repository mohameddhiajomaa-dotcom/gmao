import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

/**
 * Réponses par défaut des appels faits sur toutes les pages (cloche des notifications).
 * `server.resetHandlers()` revient à ces réponses après chaque test.
 */
export const defaultHandlers = [
  // Accueil : aucun widget par défaut (chaque test d'accueil déclare les siens).
  http.get("*/api/v1/dashboard/", () => HttpResponse.json({ widgets: [] })),
  http.get("*/api/v1/notifications/unread-count/", () => HttpResponse.json({ count: 0 })),
  http.get("*/api/v1/notifications/", () =>
    HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
  ),
  // Vues enregistrées, chargées par les listes qui en proposent.
  http.get("*/api/v1/saved-views/", () =>
    HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
  ),
  // « Ma fiche » du menu utilisateur : pas de fiche liée par défaut.
  http.get("*/api/v1/employees/me/", () => new HttpResponse(null, { status: 404 })),
  // Fiche OT (bloc 3.2) : aucune préventive à réaliser pendant l'OT par défaut.
  http.get("*/api/v1/work-orders/:id/opportunities/", () =>
    HttpResponse.json({ candidates: [], accepted: [], can_accept: false }),
  ),
  // Filtre sur mesure des listes (bloc 6.3) : un champ « Équipe » par défaut.
  http.get("*/api/v1/filters/:resource/schema/", ({ params }) =>
    HttpResponse.json({
      resource: params.resource,
      fields: [
        {
          key: "team",
          label: "Équipe",
          group: "OT",
          type: "ref",
          operators: ["in", "not_in", "empty", "not_empty"],
          choices: null,
          has_options: true,
          suggest: true,
        },
      ],
    }),
  ),
  http.get("*/api/v1/filters/:resource/options/:field/", () => HttpResponse.json([])),
  http.get("*/api/v1/filters/:resource/suggest/", () => HttpResponse.json([])),
  // Paramétrage machine (lot 18) : rien par défaut.
  http.get("*/api/v1/machine-parameters/", () =>
    HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
  ),
  http.get("*/api/v1/parameter-changes/", () =>
    HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
  ),
  http.get("*/api/v1/recipes/", () =>
    HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
  ),
  http.get("*/api/v1/controller-programs/", () =>
    HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
  ),
  http.get("*/api/v1/products/", () =>
    HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
  ),
  // Widgets sur mesure (bloc 4.1) : aucun par défaut.
  http.get("*/api/v1/custom-widgets/", () =>
    HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
  ),
  // Tuiles de synthèse du stock et des plans préventifs (bloc 5.1).
  http.get("*/api/v1/stock/summary/", () =>
    HttpResponse.json({ value: "0.000", below_safety: 0, below_reorder: 0, expiring: 0 }),
  ),
  http.get("*/api/v1/pm-plans/summary/", () =>
    HttpResponse.json({ overdue: 0, week: 0, month: 0, suspended: 0 }),
  ),
  // Modèles de machine, proposés en filtre par la liste des machines.
  http.get("*/api/v1/machine-templates/", () =>
    HttpResponse.json({ count: 0, next: null, previous: null, results: [] }),
  ),
];

export const server = setupServer(...defaultHandlers);
