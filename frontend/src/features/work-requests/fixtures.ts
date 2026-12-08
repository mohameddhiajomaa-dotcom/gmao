import type { Me } from "@/lib/auth/session";
import { meFixture, READER_PERMISSIONS, SITE_SFX } from "@/test/fixtures";
import type { WorkRequest } from "./api";

export const MACHINE_ID = "0193a1b2-0000-7000-8000-000000000e01";
export const REQUEST_ID = "0193a1b2-0000-7000-8000-000000000e11";
export const URGENT_ID = "0193a1b2-0000-7000-8000-000000000e12";
export const WORK_ORDER_ID = "0193a1b2-0000-7000-8000-000000000e21";

export function workRequest(overrides: Partial<WorkRequest> = {}): WorkRequest {
  return {
    id: REQUEST_ID,
    site: SITE_SFX,
    site_code: "SFX",
    code: "DI-2026-00001",
    asset: MACHINE_ID,
    asset_code: "PR-400",
    asset_name: "Presse 400 t",
    machine: null,
    location: null,
    location_name: null,
    title: "Fuite d'huile vérin",
    description: "",
    urgency: "NORMAL",
    production_stopped: false,
    status: "SUBMITTED",
    source: "WEB",
    requested_by: "0193a1b2-0000-7000-8000-0000000000cc",
    requested_by_name: "Walid Gharbi",
    requested_at: "2026-11-09T07:30:00Z",
    triaged_by_name: null,
    triaged_at: null,
    rejection_reason: "",
    merged_into: null,
    merged_into_code: null,
    work_order: null,
    work_order_code: null,
    work_order_state: null,
    can_cancel: true,
    on_call_notice: null,
    symptom: null,
    symptom_label: null,
    ...overrides,
  };
}

/** Demandeur : signale des problèmes et ne voit que ses demandes. */
export const requesterFixture: Me = {
  ...meFixture,
  email: "demandeur@demo.gmao",
  first_name: "Walid",
  last_name: "Gharbi",
  full_name: "Walid Gharbi",
  sites: [{ id: SITE_SFX, code: "SFX", name: "Usine de Sfax" }],
  roles: [{ code: "requester", name: "Demandeur", site_id: SITE_SFX }],
  permissions: {
    [SITE_SFX]: [
      "core.view_site",
      "locations.view_location",
      "assets.view_asset",
      "work.add_workrequest",
      "work.view_own_workrequest",
    ],
  },
};

/** Technicien : signale, lit les demandes et les OT de son site, exécute les siens. */
export const WORK_TECHNICIAN_PERMISSIONS = [
  "core.view_site",
  ...READER_PERMISSIONS,
  "work.add_workrequest",
  "work.view_workrequest",
  "work.view_workorder",
  "work.execute_own_workorder",
  "work.view_workorderstatus",
  "work.view_workordertransition",
];
