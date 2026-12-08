import {
  Controller,
  useWatch,
  type Control,
  type FieldErrors,
  type UseFormRegister,
} from "react-hook-form";
import { useTranslation } from "react-i18next";
import { Field } from "@/components/form/Field";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useCompanyOptions } from "@/features/companies/api";
import { useDepartments, useJobTitles, useTrades } from "@/features/people-settings/api";
import { useTeams } from "@/features/teams/api";
import { contractTypeEnumValues, employeeCategoryEnumValues } from "@/lib/api/schema";
import type { EmployeeFormValues } from "./employee-form-values";
import { EmployeePicker } from "./EmployeePicker";

type Props = {
  register: UseFormRegister<EmployeeFormValues>;
  control: Control<EmployeeFormValues>;
  errors: FieldErrors<EmployeeFormValues>;
  /** Fiche modifiée : le matricule ne change plus, la personne n'est pas son propre chef. */
  employeeId?: string;
  disabled?: boolean;
};

/** Identité professionnelle, rattachement, contrat, coordonnées et métiers (SPEC 9.1). */
export function EmployeeFields({ register, control, errors, employeeId, disabled = false }: Props) {
  const { t } = useTranslation();
  const site = useWatch({ control, name: "site" });
  const contract = useWatch({ control, name: "contract_type" });
  const chosenTrades = useWatch({ control, name: "trade_ids" });
  const { data: jobTitles = [] } = useJobTitles();
  const { data: departments = [] } = useDepartments();
  const { data: trades = [] } = useTrades();
  const { data: teams = [] } = useTeams(site || null);
  const { data: companies = [] } = useCompanyOptions();
  const text = (name: keyof EmployeeFormValues, label: string, type = "text") => (
    <Field
      id={`employee-${name}`}
      label={label}
      error={errors[name]?.message as string | undefined}
    >
      <Input id={`employee-${name}`} type={type} disabled={disabled} {...register(name)} />
    </Field>
  );
  const select = (
    name: keyof EmployeeFormValues,
    label: string,
    options: { value: string; label: string }[],
    empty = "—",
  ) => (
    <Field
      id={`employee-${name}`}
      label={label}
      error={errors[name]?.message as string | undefined}
    >
      <NativeSelect
        id={`employee-${name}`}
        className="w-full"
        disabled={disabled}
        {...register(name)}
      >
        <NativeSelectOption value="">{empty}</NativeSelectOption>
        {options.map((option) => (
          <NativeSelectOption key={option.value} value={option.value}>
            {option.label}
          </NativeSelectOption>
        ))}
      </NativeSelect>
    </Field>
  );

  return (
    <div className="grid gap-4">
      <div className="grid gap-4 sm:grid-cols-3">
        {text("last_name", t("employees.lastName"))}
        {text("first_name", t("employees.firstName"))}
        {text("hire_date", t("employees.hireDate"), "date")}
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        {select(
          "job_title",
          t("employees.jobTitle"),
          jobTitles.map((row) => ({ value: row.id, label: row.name })),
        )}
        {select(
          "department",
          t("employees.department"),
          departments.map((row) => ({ value: row.id, label: `${row.code} · ${row.name}` })),
        )}
        {select(
          "team",
          t("employees.team"),
          teams.map((row) => ({ value: row.id, label: row.name })),
        )}
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Controller
          control={control}
          name="manager"
          render={({ field }) => (
            <EmployeePicker
              id="employee-manager"
              label={t("employees.manager")}
              value={field.value ?? null}
              onChange={field.onChange}
              excludeId={employeeId}
              disabled={disabled}
            />
          )}
        />
        <Field id="employee-contract_type" label={t("employees.contract")}>
          <NativeSelect
            id="employee-contract_type"
            className="w-full"
            disabled={disabled}
            {...register("contract_type")}
          >
            {contractTypeEnumValues.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {t(`employees.contracts.${value}`)}
              </NativeSelectOption>
            ))}
          </NativeSelect>
        </Field>
        {contract === "SUBCONTRACTOR" &&
          select(
            "employer_company",
            t("employees.employerCompany"),
            companies.map((row) => ({ value: row.id, label: row.name })),
          )}
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        {select(
          "category",
          t("employees.category"),
          employeeCategoryEnumValues.map((value) => ({
            value,
            label: t(`employees.categories.${value}`),
          })),
          t("employees.categoryFromJobTitle"),
        )}
        {text("work_phone", t("employees.workPhone"))}
        {text("work_email", t("employees.workEmail"), "email")}
      </div>
      <fieldset className="grid gap-2">
        <legend className="mb-1 text-sm font-medium">{t("employees.trades")}</legend>
        <Controller
          control={control}
          name="trade_ids"
          render={({ field }) => (
            <div className="flex flex-wrap gap-4">
              {trades.map((trade) => (
                <div key={trade.id} className="flex items-center gap-2">
                  <Checkbox
                    id={`employee-trade-${trade.code}`}
                    disabled={disabled}
                    checked={field.value.includes(trade.id)}
                    onCheckedChange={(checked) =>
                      field.onChange(
                        checked === true
                          ? [...field.value, trade.id]
                          : field.value.filter((id) => id !== trade.id),
                      )
                    }
                  />
                  <Label htmlFor={`employee-trade-${trade.code}`}>{trade.name}</Label>
                </div>
              ))}
            </div>
          )}
        />
        {chosenTrades.length > 1 &&
          select(
            "primary_trade",
            t("employees.primaryTrade"),
            trades
              .filter((trade) => chosenTrades.includes(trade.id))
              .map((trade) => ({ value: trade.id, label: trade.name })),
            t("employees.firstTrade"),
          )}
      </fieldset>
    </div>
  );
}
