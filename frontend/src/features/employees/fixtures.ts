import { SITE_SFX } from "@/test/fixtures";
import type { Employee } from "./api";

export const TECH_ID = "0193a1b2-0000-7000-8000-000000000d01";
export const CHIEF_ID = "0193a1b2-0000-7000-8000-000000000d02";
export const EXTERNAL_ID = "0193a1b2-0000-7000-8000-000000000d03";
export const TEAM_ID = "0193a1b2-0000-7000-8000-000000000d11";
export const MEC_ID = "0193a1b2-0000-7000-8000-000000000d21";
export const ELE_ID = "0193a1b2-0000-7000-8000-000000000d22";
export const TECH_TITLE_ID = "0193a1b2-0000-7000-8000-000000000d31";
export const COMPANY_ID = "0193a1b2-0000-7000-8000-000000000d41";

export function employee(overrides: Partial<Employee> = {}): Employee {
  return {
    id: TECH_ID,
    site: SITE_SFX,
    site_code: "SFX",
    employee_number: "M0011",
    first_name: "Amine",
    last_name: "Ben Ali",
    full_name: "Amine Ben Ali",
    job_title: TECH_TITLE_ID,
    job_title_name: "Technicien de maintenance",
    department: null,
    department_name: null,
    manager: CHIEF_ID,
    manager_name: "Sami Gharbi",
    team: TEAM_ID,
    team_name: "Équipe mécanique",
    hire_date: "2019-03-15",
    contract_type: "PERMANENT",
    category: "TECHNICIAN",
    status: "ACTIVE",
    status_changed_at: null,
    work_phone: "+216 74 000 111",
    work_email: "a.benali@demo.tn",
    user: null,
    user_email: null,
    employer_company: null,
    employer_company_name: null,
    external_ref: "",
    is_external: false,
    trades: [{ trade: MEC_ID, trade_code: "MEC", trade_name: "Mécanique", is_primary: true }],
    standard_cost: null,
    is_absent: false,
    anonymized_at: null,
    created_at: "2026-11-09T08:00:00Z",
    updated_at: "2026-11-09T08:00:00Z",
    ...overrides,
  };
}

export const external = employee({
  id: EXTERNAL_ID,
  employee_number: "X0001",
  first_name: "Walid",
  last_name: "Sassi",
  full_name: "Walid Sassi",
  contract_type: "SUBCONTRACTOR",
  is_external: true,
  employer_company: COMPANY_ID,
  employer_company_name: "Hydraulique Sfax Services",
  status: "INACTIVE",
  team: null,
  team_name: null,
});
