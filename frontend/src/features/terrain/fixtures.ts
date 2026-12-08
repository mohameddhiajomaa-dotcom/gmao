import { SITE_SFX } from "@/test/fixtures";
import type { Snapshot, SnapshotWorkOrder } from "./offline/db";

/** Données de test de l'application terrain (lot 26). */
export const TECH = { id: "0193a1b2-0000-7000-8000-0000000000c1", full_name: "Sami Trabelsi" };
export const WO_A = "0193a1b2-0000-7000-8000-00000000d0a1";
export const WO_B = "0193a1b2-0000-7000-8000-00000000d0b2";
export const WO_NEXT = "0193a1b2-0000-7000-8000-00000000d0c3";
export const MACHINE = "0193a1b2-0000-7000-8000-00000000a501";
export const MACHINE_2 = "0193a1b2-0000-7000-8000-00000000a502";
export const ASSET_CLASS = "0193a1b2-0000-7000-8000-00000000ac01";
export const STORE = "0193a1b2-0000-7000-8000-00000000f001";
export const ITEM_SEAL = "0193a1b2-0000-7000-8000-00000000e001";
export const ITEM_FILTER = "0193a1b2-0000-7000-8000-00000000e002";
export const ITEM_SERIAL = "0193a1b2-0000-7000-8000-00000000e003";
export const PART_SEAL = "0193a1b2-0000-7000-8000-00000000b001";
export const PART_SERIAL = "0193a1b2-0000-7000-8000-00000000b002";
export const TASK_CHECK = "0193a1b2-0000-7000-8000-00000000c001";
export const TASK_MEASURE = "0193a1b2-0000-7000-8000-00000000c002";
export const TASK_TEXT = "0193a1b2-0000-7000-8000-00000000c003";
export const STEP_LOCK = "0193a1b2-0000-7000-8000-00000000d101";
export const STEP_UNLOCK = "0193a1b2-0000-7000-8000-00000000d102";
export const CODE_CLASS = "0193a1b2-0000-7000-8000-00000000fc01";
export const CODE_PROBLEM = "0193a1b2-0000-7000-8000-00000000fc02";
export const CODE_CAUSE = "0193a1b2-0000-7000-8000-00000000fc03";
export const CODE_REMEDY = "0193a1b2-0000-7000-8000-00000000fc04";

function at(hours: number, dayOffset = 0): string {
  const moment = new Date();
  moment.setDate(moment.getDate() + dayOffset);
  moment.setHours(hours, 0, 0, 0);
  return moment.toISOString();
}

const EMPTY_CLOSURE: SnapshotWorkOrder["closure"] = {
  failure_class: null,
  failure_problem: null,
  failure_cause: null,
  failure_remedy: null,
  failure_to_classify: false,
  failure_observed: "",
  completion_report: "",
  signed_at: null,
  signed_by_name: "",
};

export function workOrderFixture(overrides: Partial<SnapshotWorkOrder> = {}): SnapshotWorkOrder {
  return {
    id: WO_A,
    code: "OT-2026-00151",
    title: "Fuite d'huile vérin",
    description: "Fuite au niveau du vérin principal.",
    priority: 1,
    work_type: "Correctif",
    base_state: "APPROVED",
    status_label: "Approuvé",
    site_id: SITE_SFX,
    asset: { id: MACHINE, code: "PR-250", name: "Presse 250 t", asset_class_id: ASSET_CLASS },
    place: "Bât. B › Emboutissage",
    planned_start: at(8),
    planned_end: at(10),
    due_date: at(18),
    actual_start: null,
    actual_end: null,
    production_stopped: true,
    requires_loto: true,
    requires_permit: false,
    permit_ok: false,
    can_execute: true,
    can_start: true,
    can_complete: true,
    my_timer_started_at: null,
    is_corrective: true,
    loto_steps: [
      {
        id: STEP_LOCK,
        phase: "LOCK",
        sequence: 1,
        isolation_point: "Sectionneur Q1",
        instruction: "Cadenasser en position 0.",
        done_at: null,
      },
      {
        id: STEP_UNLOCK,
        phase: "UNLOCK",
        sequence: 1,
        isolation_point: "Sectionneur Q1",
        instruction: "",
        done_at: null,
      },
    ],
    tasks: [
      {
        id: TASK_CHECK,
        sequence: 1,
        description: "Contrôler l'absence de fuite",
        result_type: "CHECK",
        unit: "",
        expected_min: null,
        expected_max: null,
        result: "",
        measured_value: null,
        comment: "",
        done_at: null,
      },
      {
        id: TASK_MEASURE,
        sequence: 2,
        description: "Mesurer la pression",
        result_type: "MEASURE",
        unit: "bar",
        expected_min: "2.0000",
        expected_max: "5.0000",
        result: "",
        measured_value: null,
        comment: "",
        done_at: null,
      },
    ],
    parts: [
      {
        id: PART_SEAL,
        item_id: ITEM_SEAL,
        item_code: "JNT-80",
        item_name: "Joint de vérin 80 mm",
        unit: "pce",
        stocked: true,
        serialized: false,
        warehouse_id: STORE,
        quantity_planned: "2.000",
        quantity_used: "0.000",
        available: "10.000",
      },
      {
        id: PART_SERIAL,
        item_id: ITEM_SERIAL,
        item_code: "MOT-15",
        item_name: "Moteur 15 kW",
        unit: "pce",
        stocked: true,
        serialized: true,
        warehouse_id: STORE,
        quantity_planned: "1.000",
        quantity_used: "0.000",
        available: "1.000",
      },
    ],
    closure: { ...EMPTY_CLOSURE },
    ...overrides,
  };
}

export function snapshotFixture(): Snapshot {
  return {
    generated_at: new Date().toISOString(),
    profile: {
      user_id: TECH.id,
      full_name: TECH.full_name,
      employee_id: "0193a1b2-0000-7000-8000-0000000000e9",
      site_ids: [SITE_SFX],
    },
    work_orders: [
      workOrderFixture(),
      workOrderFixture({
        id: WO_B,
        code: "OT-2026-00142",
        title: "Graissage convoyeur",
        priority: 2,
        work_type: "Préventif",
        base_state: "IN_PROGRESS",
        status_label: "En cours",
        asset: { id: MACHINE_2, code: "CNV-12", name: "Convoyeur 12", asset_class_id: null },
        place: "Bât. A › Expédition",
        planned_start: at(7),
        actual_start: at(7),
        requires_loto: false,
        can_start: false,
        my_timer_started_at: new Date(Date.now() - 72 * 60_000).toISOString(),
        is_corrective: false,
        loto_steps: [],
        tasks: [
          {
            id: TASK_TEXT,
            sequence: 1,
            description: "Noter l'état de la chaîne",
            result_type: "TEXT",
            unit: "",
            expected_min: null,
            expected_max: null,
            result: "",
            measured_value: null,
            comment: "",
            done_at: null,
          },
        ],
        parts: [],
      }),
      workOrderFixture({
        id: WO_NEXT,
        code: "OT-2026-00160",
        title: "Contrôle annuel du pont roulant",
        priority: 3,
        work_type: "Réglementaire",
        planned_start: at(9, 3),
        planned_end: at(11, 3),
        due_date: at(18, 3),
        requires_loto: false,
        loto_steps: [],
        parts: [],
        is_corrective: false,
      }),
    ],
    machines: [
      {
        id: MACHINE,
        code: "PR-250",
        name: "Presse 250 t",
        site_id: SITE_SFX,
        asset_class_id: ASSET_CLASS,
        place: "Bât. B › Emboutissage",
      },
      {
        id: MACHINE_2,
        code: "CNV-12",
        name: "Convoyeur 12",
        site_id: SITE_SFX,
        asset_class_id: null,
        place: "Bât. A › Expédition",
      },
    ],
    items: [
      {
        id: ITEM_FILTER,
        code: "FLT-10",
        name: "Filtre hydraulique",
        unit: "pce",
        serialized: false,
        warehouses: [
          {
            id: STORE,
            code: "MAG-SFX",
            name: "Magasin central",
            site_id: SITE_SFX,
            available: "6.000",
          },
        ],
      },
      {
        id: ITEM_SEAL,
        code: "JNT-80",
        name: "Joint de vérin 80 mm",
        unit: "pce",
        serialized: false,
        warehouses: [
          {
            id: STORE,
            code: "MAG-SFX",
            name: "Magasin central",
            site_id: SITE_SFX,
            available: "8.000",
          },
        ],
      },
    ],
    failure_codes: [
      {
        id: CODE_CLASS,
        level: "CLASS",
        code: "MEC",
        label: "Mécanique",
        parent_id: null,
        asset_class_ids: [ASSET_CLASS],
      },
      {
        id: CODE_PROBLEM,
        level: "PROBLEM",
        code: "MEC-FUI",
        label: "Fuite",
        parent_id: CODE_CLASS,
        asset_class_ids: [],
      },
      {
        id: CODE_CAUSE,
        level: "CAUSE",
        code: "MEC-FUI-C1",
        label: "Joint usé",
        parent_id: CODE_PROBLEM,
        asset_class_ids: [],
      },
      {
        id: CODE_REMEDY,
        level: "REMEDY",
        code: "MEC-FUI-C1-R1",
        label: "Remplacer le joint",
        parent_id: CODE_CAUSE,
        asset_class_ids: [],
      },
    ],
    symptoms: [{ id: "0193a1b2-0000-7000-8000-00000000aa01", label: "Fuite" }],
  };
}
