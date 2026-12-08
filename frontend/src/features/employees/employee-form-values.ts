import type { TFunction } from "i18next";
import { z } from "zod";
import { contractTypeEnumValues } from "@/lib/api/schema";
import type { ContractType, Employee } from "./api";
import type { EmployeeOption } from "./EmployeePicker";

export function employeeSchema(t: TFunction) {
  const required = t("validation.required");
  const text = (max: number) => z.string().trim().max(max, t("validation.maxLength", { max }));
  return z
    .object({
      site: z.string().min(1, required),
      employee_number: text(30).min(1, required),
      last_name: text(100).min(1, required),
      first_name: text(100).min(1, required),
      job_title: z.string(),
      department: z.string(),
      team: z.string(),
      manager: z.custom<EmployeeOption | null>(),
      hire_date: z.string(),
      contract_type: z.enum(contractTypeEnumValues as [ContractType, ...ContractType[]]),
      employer_company: z.string(),
      category: z.string(),
      work_phone: text(30),
      work_email: z.union([z.literal(""), z.string().trim().email(t("validation.email"))]),
      trade_ids: z.array(z.string()),
      primary_trade: z.string(),
    })
    .superRefine((values, context) => {
      if (values.contract_type === "SUBCONTRACTOR" && !values.employer_company) {
        context.addIssue({
          code: "custom",
          path: ["employer_company"],
          message: t("employees.companyRequired"),
        });
      }
    });
}

export type EmployeeFormValues = z.infer<ReturnType<typeof employeeSchema>>;

export function employeeDefaults(employee?: Employee, site?: string): EmployeeFormValues {
  const primary = employee?.trades.find((row) => row.is_primary)?.trade ?? "";
  return {
    site: employee?.site ?? site ?? "",
    employee_number: employee?.employee_number ?? "",
    last_name: employee?.last_name ?? "",
    first_name: employee?.first_name ?? "",
    job_title: employee?.job_title ?? "",
    department: employee?.department ?? "",
    team: employee?.team ?? "",
    manager:
      employee?.manager && employee.manager_name
        ? { id: employee.manager, employee_number: "", full_name: employee.manager_name }
        : null,
    hire_date: employee?.hire_date ?? "",
    contract_type: employee?.contract_type ?? "PERMANENT",
    employer_company: employee?.employer_company ?? "",
    category: employee?.category ?? "",
    work_phone: employee?.work_phone ?? "",
    work_email: employee?.work_email ?? "",
    trade_ids: employee?.trades.map((row) => row.trade) ?? [],
    primary_trade: primary,
  };
}

/** Corps commun à la création et à la modification (sans site ni matricule). En modification,
 * « Celle de la fonction » envoie `null` : retour à la catégorie de la fonction (défaut 44). */
export function toEmployeeBody(values: EmployeeFormValues, { editing = false } = {}) {
  const external = values.contract_type === "SUBCONTRACTOR";
  return {
    last_name: values.last_name,
    first_name: values.first_name,
    job_title: values.job_title || null,
    department: values.department || null,
    team: values.team || null,
    manager: values.manager?.id ?? null,
    hire_date: values.hire_date || null,
    contract_type: values.contract_type,
    employer_company: external ? values.employer_company || null : null,
    ...(values.category
      ? { category: values.category as Employee["category"] }
      : editing
        ? { category: null }
        : {}),
    work_phone: values.work_phone,
    work_email: values.work_email,
    trade_ids: values.trade_ids,
    primary_trade: values.primary_trade || values.trade_ids[0] || null,
  };
}
