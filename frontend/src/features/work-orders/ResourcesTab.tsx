import { Link, useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useCompanies } from "@/features/companies/api";
import { useEmployeeOptions } from "@/features/employees/api";
import { ItemPicker, type ItemOption } from "@/features/items/ItemPicker";
import { useTrades } from "@/features/people-settings/api";
import { useRequestPurchase } from "@/features/purchasing/api";
import { isApiError } from "@/lib/api/errors";
import { OverrideDialog } from "@/features/certifications/OverrideDialog";
import { RequirementsSection } from "@/features/certifications/RequirementsSection";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { formatCost, toDecimal } from "@/lib/format";
import { ReplacementsSection } from "./ReplacementsSection";
import { SupplyStatus } from "./SupplyStatus";
import { useLookupOptions, type WorkOrder } from "./api";
import {
  useAddAssignment,
  useAddPart,
  useAddService,
  useAddTool,
  useAssignments,
  useDeleteAssignment,
  useDeletePart,
  useDeleteService,
  useDeleteTool,
  useIssuePart,
  useParts,
  useReturnPart,
  useServices,
  useTools,
  useUpdatePart,
  type Part,
} from "./resources-api";

function failed(error: unknown, fallback: string) {
  toast.error(isApiError(error) ? error.detail : fallback);
}

function fieldErrors(error: unknown): string | null {
  if (!isApiError(error)) return null;
  const first = Object.values(error.errors ?? {})[0] as string[] | undefined;
  return first?.[0] ?? error.detail;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="grid gap-2">
      <h2 className="text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

/** Ressources prévues et réelles (SPEC 6) : main d'œuvre, pièces, outillage, sous-traitance. */
export function ResourcesTab({ workOrder }: { workOrder: WorkOrder }) {
  const { t } = useTranslation();
  const canWrite = workOrder.can_change || workOrder.can_execute;
  return (
    <div className="grid max-w-5xl gap-8">
      <RequirementsSection workOrderId={workOrder.id} canEdit={workOrder.can_change} />
      <Section title={t("workOrders.resources.labour")}>
        <LabourSection workOrder={workOrder} />
      </Section>
      <Section title={t("workOrders.resources.parts")}>
        <PartsSection workOrder={workOrder} canWrite={canWrite} />
      </Section>
      <Section title={t("workOrders.replacement.section")}>
        <ReplacementsSection workOrder={workOrder} />
      </Section>
      <Section title={t("workOrders.resources.tools")}>
        <ToolsSection workOrder={workOrder} canWrite={canWrite} />
      </Section>
      <Section title={t("workOrders.resources.services")}>
        <ServicesSection workOrder={workOrder} canWrite={canWrite} />
      </Section>
    </div>
  );
}

function LabourSection({ workOrder }: { workOrder: WorkOrder }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: rows = [] } = useAssignments(workOrder.id);
  const { data: trades = [] } = useTrades();
  const { data: employees = [] } = useEmployeeOptions(workOrder.site);
  const add = useAddAssignment(workOrder.id);
  const remove = useDeleteAssignment(workOrder.id);
  const { data: me } = useMe();
  const [pending, setPending] = useState<{
    body: Parameters<typeof add.mutateAsync>[0];
    issues: string[];
  } | null>(null);
  const [trade, setTrade] = useState("");
  const [employee, setEmployee] = useState("");
  const [hours, setHours] = useState("");
  const [headcount, setHeadcount] = useState("1");
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!trade || !hours.trim()) {
      setError(t("workOrders.resources.tradeAndHours"));
      return;
    }
    setError(null);
    const body = {
      trade,
      employee: employee || null,
      planned_hours: toDecimal(hours),
      headcount: Number(headcount) || 1,
    };
    try {
      await send(body);
    } catch (failure) {
      // Règle 13 : exigences non remplies ; un planificateur peut forcer avec un motif.
      const issues = isApiError(failure) ? failure.errors?.employee : undefined;
      if (Array.isArray(issues) && hasPerm(me, "work.plan_workorder", workOrder.site)) {
        setPending({ body, issues: issues.map(String) });
        return;
      }
      setError(fieldErrors(failure) ?? t("common.unexpectedError"));
    }
  }

  async function send(body: Parameters<typeof add.mutateAsync>[0]) {
    const saved = await add.mutateAsync(body);
    for (const warning of saved.warnings ?? []) toast.warning(warning);
    setEmployee("");
    setHours("");
    setHeadcount("1");
  }

  return (
    <>
      {pending && (
        <OverrideDialog
          issues={pending.issues}
          onConfirm={(reason) => send({ ...pending.body, override_reason: reason })}
          onOpenChange={(open) => !open && setPending(null)}
        />
      )}
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("workOrders.resources.noLabour")}</p>
      ) : (
        <table className="w-full text-sm">
          <thead className="text-left text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">{t("workOrders.resources.trade")}</th>
              <th className="py-1 font-medium">{t("workOrders.resources.employee")}</th>
              <th className="py-1 font-medium">{t("workOrders.resources.plannedHours")}</th>
              <th className="py-1 font-medium">{t("workOrders.resources.headcount")}</th>
              {workOrder.labor_cost_visible && (
                <th className="py-1 font-medium">{t("workOrders.resources.plannedCost")}</th>
              )}
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-t">
                <td className="py-2">{row.trade_name}</td>
                <td className="py-2">
                  {row.employee_name ?? t("workOrders.resources.toAssign")}
                  {row.check_result && row.check_result !== "OK" && (
                    <Badge
                      variant="outline"
                      className="ml-2"
                      title={[...(row.checks ?? []), row.override_reason ?? ""]
                        .filter(Boolean)
                        .join(" · ")}
                    >
                      {t(`certifications.checkResults.${row.check_result}`)}
                    </Badge>
                  )}
                  {row.to_reassign && (
                    <Badge variant="destructive" className="ml-2" title={row.to_reassign_reason}>
                      {t("workOrders.resources.toReassign")}
                    </Badge>
                  )}
                </td>
                <td className="py-2">{Number(row.planned_hours)}</td>
                <td className="py-2">{row.headcount}</td>
                {workOrder.labor_cost_visible && (
                  <td className="py-2 font-mono">
                    {row.planned_cost
                      ? formatCost(row.planned_cost, language)
                      : t("workOrders.costUndefined")}
                  </td>
                )}
                <td className="py-2 text-right">
                  {workOrder.can_assign && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() =>
                        remove
                          .mutateAsync(row.id)
                          .catch((e) => failed(e, t("common.unexpectedError")))
                      }
                    >
                      {t("common.delete")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {workOrder.can_assign && (
        <form onSubmit={onSubmit} noValidate className="grid items-end gap-3 sm:grid-cols-5">
          <Field id="labour-trade" label={t("workOrders.resources.trade")}>
            <NativeSelect
              id="labour-trade"
              className="w-full"
              value={trade}
              onChange={(event) => setTrade(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {trades.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="labour-employee" label={t("workOrders.resources.employee")}>
            <NativeSelect
              id="labour-employee"
              className="w-full"
              value={employee}
              onChange={(event) => setEmployee(event.target.value)}
            >
              <NativeSelectOption value="">{t("workOrders.resources.toAssign")}</NativeSelectOption>
              {employees.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.full_name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="labour-hours" label={t("workOrders.resources.plannedHours")}>
            <Input
              id="labour-hours"
              inputMode="decimal"
              value={hours}
              onChange={(event) => setHours(event.target.value)}
            />
          </Field>
          <Field id="labour-headcount" label={t("workOrders.resources.headcount")}>
            <Input
              id="labour-headcount"
              type="number"
              min={1}
              value={headcount}
              onChange={(event) => setHeadcount(event.target.value)}
            />
          </Field>
          <Button type="submit" variant="outline" disabled={add.isPending}>
            {t("workOrders.resources.add")}
          </Button>
          {error && <p className="text-sm text-destructive sm:col-span-5">{error}</p>}
        </form>
      )}
    </>
  );
}

function PartsSection({ workOrder, canWrite }: { workOrder: WorkOrder; canWrite: boolean }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const locked = ["CLOSED", "CANCELLED"].includes(workOrder.base_state);
  // Sortir et retourner : qui exécute l'OT, ou le magasinier (matrice, lot 8).
  const canIssue =
    !locked && (workOrder.can_execute || hasPerm(me, "inventory.issue_stock", workOrder.site));
  const [stockAction, setStockAction] = useState<{ part: Part; mode: "issue" | "return" } | null>(
    null,
  );
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: rows = [] } = useParts(workOrder.id);
  const add = useAddPart(workOrder.id);
  const update = useUpdatePart(workOrder.id);
  const remove = useDeletePart(workOrder.id);
  const navigate = useNavigate();
  const requestPurchase = useRequestPurchase(workOrder.id);
  // Demander l'achat : qui crée des DA sur le site de l'OT (pièce non stockée, ou en rupture).
  const canRequest = !locked && hasPerm(me, "purchasing.add_purchaserequest", workOrder.site);
  const [item, setItem] = useState<ItemOption | null>(null);
  const [description, setDescription] = useState("");
  const [planned, setPlanned] = useState("");
  const [used, setUsed] = useState("");
  const [unitCost, setUnitCost] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await add.mutateAsync({
        item: item?.id ?? null,
        description: item ? "" : description.trim(),
        quantity_planned: planned ? toDecimal(planned) : "0",
        quantity_used: used ? toDecimal(used) : "0",
        unit_cost: !item && unitCost ? toDecimal(unitCost) : null,
      });
      setItem(null);
      setDescription("");
      setPlanned("");
      setUsed("");
      setUnitCost("");
    } catch (failure) {
      setError(fieldErrors(failure) ?? t("common.unexpectedError"));
    }
  }

  return (
    <>
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("workOrders.resources.noParts")}</p>
      ) : (
        <table className="w-full text-sm">
          <thead className="text-left text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">{t("workOrders.resources.part")}</th>
              <th className="py-1 font-medium">{t("workOrders.resources.quantityPlanned")}</th>
              <th className="py-1 font-medium">{t("workOrders.resources.quantityUsed")}</th>
              <th className="py-1 font-medium">{t("workOrders.resources.unitCost")}</th>
              <th className="py-1 font-medium">{t("workOrders.resources.cost")}</th>
              <th className="py-1 text-right font-medium">{t("purchasing.tracking.supply")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-t">
                <td className="py-2">
                  {row.item_code ? (
                    <>
                      <span className="font-mono">{row.item_code}</span> · {row.item_name}
                    </>
                  ) : (
                    row.description
                  )}
                  {row.is_stocked && (
                    <div className="text-xs text-muted-foreground">
                      {t("workOrders.resources.stockLine", {
                        warehouse: row.warehouse_code ?? "—",
                        reserved: Number(row.qty_reserved),
                        available: row.qty_available == null ? "—" : Number(row.qty_available),
                      })}
                    </div>
                  )}
                </td>
                <td className="py-2">
                  {Number(row.quantity_planned)} {row.unit_code}
                </td>
                <td className="py-2">
                  {canWrite && !row.is_stocked ? (
                    <Input
                      className="w-24"
                      inputMode="decimal"
                      aria-label={t("workOrders.resources.usedOf", {
                        part: row.item_name ?? row.description,
                      })}
                      defaultValue={Number(row.quantity_used)}
                      onBlur={(event) => {
                        const value = toDecimal(event.target.value || "0");
                        if (Number(value) !== Number(row.quantity_used)) {
                          update
                            .mutateAsync({ rowId: row.id, body: { quantity_used: value } })
                            .catch((e) => failed(e, t("common.unexpectedError")));
                        }
                      }}
                    />
                  ) : (
                    Number(row.quantity_used)
                  )}
                </td>
                <td className="py-2 font-mono">
                  {row.unit_cost ? formatCost(row.unit_cost, language) : "—"}
                </td>
                <td className="py-2 font-mono">
                  {row.cost ? formatCost(row.cost, language) : t("workOrders.costUndefined")}
                </td>
                <td className="py-2 text-right">
                  {row.purchase_request ? (
                    <Link
                      to="/purchasing/requests/$requestId"
                      params={{ requestId: row.purchase_request.id }}
                      className="mr-2 text-xs underline-offset-4 hover:underline"
                    >
                      {t("purchasing.fromWorkOrder.linked", {
                        code: row.purchase_request.code,
                        status: t(`purchasing.requests.statuses.${row.purchase_request.status}`),
                      })}
                    </Link>
                  ) : null}
                  {row.supply && <SupplyStatus supply={row.supply} />}
                  {canRequest &&
                    needsPurchase(row) &&
                    (!row.purchase_request ||
                      ["REJECTED", "CANCELLED"].includes(row.purchase_request.status)) && (
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={requestPurchase.isPending}
                        aria-label={t("purchasing.fromWorkOrder.requestOf", {
                          part: row.item_name ?? row.description,
                        })}
                        onClick={() =>
                          requestPurchase
                            .mutateAsync(row.id)
                            .then((created) => {
                              toast.success(
                                t("purchasing.fromWorkOrder.requested", { code: created.code }),
                              );
                              return navigate({
                                to: "/purchasing/requests/$requestId",
                                params: { requestId: created.id },
                              });
                            })
                            .catch((e) => failed(e, t("common.unexpectedError")))
                        }
                      >
                        {t("purchasing.fromWorkOrder.request")}
                      </Button>
                    )}
                  {row.is_stocked && canIssue && (
                    <>
                      <Button
                        variant="outline"
                        size="sm"
                        aria-label={t("workOrders.resources.issueOf", {
                          part: row.item_name ?? row.description,
                        })}
                        onClick={() => setStockAction({ part: row, mode: "issue" })}
                      >
                        {t("workOrders.resources.issue")}
                      </Button>
                      {Number(row.quantity_used) > 0 && (
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={t("workOrders.resources.returnOf", {
                            part: row.item_name ?? row.description,
                          })}
                          onClick={() => setStockAction({ part: row, mode: "return" })}
                        >
                          {t("workOrders.resources.return")}
                        </Button>
                      )}
                    </>
                  )}
                  {canWrite && !(row.is_stocked && Number(row.quantity_used) > 0) && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() =>
                        remove
                          .mutateAsync(row.id)
                          .catch((e) => failed(e, t("common.unexpectedError")))
                      }
                    >
                      {t("common.delete")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {stockAction && (
        <PartStockDialog
          workOrder={workOrder}
          part={stockAction.part}
          mode={stockAction.mode}
          onClose={() => setStockAction(null)}
        />
      )}
      {canWrite && (
        <form onSubmit={onSubmit} noValidate className="grid gap-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <ItemPicker
              id="part-item"
              label={t("workOrders.resources.catalogueItem")}
              value={item}
              onChange={setItem}
            />
            {!item && (
              <Field id="part-description" label={t("workOrders.resources.freePart")}>
                <Input
                  id="part-description"
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                />
              </Field>
            )}
          </div>
          <div className="grid items-end gap-3 sm:grid-cols-4">
            <Field id="part-planned" label={t("workOrders.resources.quantityPlanned")}>
              <Input
                id="part-planned"
                inputMode="decimal"
                value={planned}
                onChange={(event) => setPlanned(event.target.value)}
              />
            </Field>
            <Field id="part-used" label={t("workOrders.resources.quantityUsed")}>
              <Input
                id="part-used"
                inputMode="decimal"
                value={used}
                onChange={(event) => setUsed(event.target.value)}
              />
            </Field>
            {!item && (
              <Field id="part-unit-cost" label={t("workOrders.resources.unitCost")}>
                <Input
                  id="part-unit-cost"
                  inputMode="decimal"
                  value={unitCost}
                  onChange={(event) => setUnitCost(event.target.value)}
                />
              </Field>
            )}
            <Button type="submit" variant="outline" disabled={add.isPending}>
              {t("workOrders.resources.add")}
            </Button>
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </form>
      )}
    </>
  );
}

function ToolsSection({ workOrder, canWrite }: { workOrder: WorkOrder; canWrite: boolean }) {
  const { t } = useTranslation();
  const { data: rows = [] } = useTools(workOrder.id);
  const { data: tools = [] } = useLookupOptions("tool");
  const add = useAddTool(workOrder.id);
  const remove = useDeleteTool(workOrder.id);
  const [tool, setTool] = useState("");
  const [quantity, setQuantity] = useState("1");

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!tool) return;
    try {
      await add.mutateAsync({ tool, quantity: Number(quantity) || 1 });
      setTool("");
      setQuantity("1");
    } catch (failure) {
      failed(failure, t("common.unexpectedError"));
    }
  }

  return (
    <>
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("workOrders.resources.noTools")}</p>
      ) : (
        <ul className="grid gap-1 text-sm">
          {rows.map((row) => (
            <li key={row.id} className="flex items-center gap-2">
              {row.tool_label} × {row.quantity}
              {canWrite && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() =>
                    remove.mutateAsync(row.id).catch((e) => failed(e, t("common.unexpectedError")))
                  }
                >
                  {t("common.delete")}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {canWrite && (
        <form onSubmit={onSubmit} noValidate className="grid items-end gap-3 sm:grid-cols-3">
          <Field id="tool-value" label={t("workOrders.resources.tool")}>
            <NativeSelect
              id="tool-value"
              className="w-full"
              value={tool}
              onChange={(event) => setTool(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {tools.map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.label_fr}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="tool-quantity" label={t("workOrders.resources.quantity")}>
            <Input
              id="tool-quantity"
              type="number"
              min={1}
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
            />
          </Field>
          <Button type="submit" variant="outline" disabled={!tool || add.isPending}>
            {t("workOrders.resources.add")}
          </Button>
        </form>
      )}
    </>
  );
}

function ServicesSection({ workOrder, canWrite }: { workOrder: WorkOrder; canWrite: boolean }) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const { data: rows = [] } = useServices(workOrder.id);
  const { data: companies } = useCompanies({ page: 1, search: "" });
  const add = useAddService(workOrder.id);
  const remove = useDeleteService(workOrder.id);
  const [company, setCompany] = useState("");
  const [description, setDescription] = useState("");
  const [estimated, setEstimated] = useState("");
  const [actual, setActual] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await add.mutateAsync({
        company,
        description: description.trim(),
        estimated_cost: estimated ? toDecimal(estimated) : null,
        actual_cost: actual ? toDecimal(actual) : null,
      });
      setCompany("");
      setDescription("");
      setEstimated("");
      setActual("");
    } catch (failure) {
      setError(fieldErrors(failure) ?? t("common.unexpectedError"));
    }
  }

  const money = (value?: string | null) => (value ? formatCost(value, language) : "—");

  return (
    <>
      {rows.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("workOrders.resources.noServices")}</p>
      ) : (
        <table className="w-full text-sm">
          <thead className="text-left text-muted-foreground">
            <tr>
              <th className="py-1 font-medium">{t("workOrders.resources.company")}</th>
              <th className="py-1 font-medium">{t("workOrders.resources.serviceDescription")}</th>
              <th className="py-1 font-medium">{t("workOrders.resources.estimatedCost")}</th>
              <th className="py-1 font-medium">{t("workOrders.resources.actualCost")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className="border-t">
                <td className="py-2">{row.company_name}</td>
                <td className="py-2">{row.description}</td>
                <td className="py-2 font-mono">{money(row.estimated_cost)}</td>
                <td className="py-2 font-mono">{money(row.actual_cost)}</td>
                <td className="py-2 text-right">
                  {canWrite && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() =>
                        remove
                          .mutateAsync(row.id)
                          .catch((e) => failed(e, t("common.unexpectedError")))
                      }
                    >
                      {t("common.delete")}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {canWrite && (
        <form onSubmit={onSubmit} noValidate className="grid items-end gap-3 sm:grid-cols-5">
          <Field id="service-company" label={t("workOrders.resources.company")}>
            <NativeSelect
              id="service-company"
              className="w-full"
              value={company}
              onChange={(event) => setCompany(event.target.value)}
            >
              <NativeSelectOption value="">—</NativeSelectOption>
              {(companies?.results ?? []).map((row) => (
                <NativeSelectOption key={row.id} value={row.id}>
                  {row.name}
                </NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Field id="service-description" label={t("workOrders.resources.serviceDescription")}>
            <Input
              id="service-description"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </Field>
          <Field id="service-estimated" label={t("workOrders.resources.estimatedCost")}>
            <Input
              id="service-estimated"
              inputMode="decimal"
              value={estimated}
              onChange={(event) => setEstimated(event.target.value)}
            />
          </Field>
          <Field id="service-actual" label={t("workOrders.resources.actualCost")}>
            <Input
              id="service-actual"
              inputMode="decimal"
              value={actual}
              onChange={(event) => setActual(event.target.value)}
            />
          </Field>
          <Button type="submit" variant="outline" disabled={!company || add.isPending}>
            {t("workOrders.resources.add")}
          </Button>
          {error && <p className="text-sm text-destructive sm:col-span-5">{error}</p>}
        </form>
      )}
    </>
  );
}

/** Sortie (quantité prévue restante proposée) ou retour d'une pièce stockée (lot 8, règle 8). */
function PartStockDialog({
  workOrder,
  part,
  mode,
  onClose,
}: {
  workOrder: WorkOrder;
  part: Part;
  mode: "issue" | "return";
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const issue = useIssuePart(workOrder.id);
  const giveBack = useReturnPart(workOrder.id);
  const remaining = Math.max(Number(part.quantity_planned) - Number(part.quantity_used), 0);
  const [quantity, setQuantity] = useState(
    String(mode === "issue" ? remaining || 1 : Number(part.quantity_used)),
  );
  const [errors, setErrors] = useState<Record<string, string>>({});
  const pending = issue.isPending || giveBack.isPending;

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setErrors({});
    try {
      if (mode === "issue") {
        const result = await issue.mutateAsync({
          rowId: part.id,
          body: { quantity: toDecimal(quantity) },
        });
        if (Number(result.shortfall) > 0) {
          toast.warning(t("stock.shortfall", { count: Number(result.shortfall) }));
        }
      } else {
        await giveBack.mutateAsync({ rowId: part.id, body: { quantity: toDecimal(quantity) } });
      }
      onClose();
    } catch (error) {
      if (isApiError(error)) {
        const fields = Object.fromEntries(
          Object.entries(error.errors ?? {}).map(([field, messages]) => [
            field,
            String((messages as string[])[0]),
          ]),
        );
        setErrors(Object.keys(fields).length ? fields : { general: error.detail });
      } else {
        toast.error(t("common.unexpectedError"));
      }
    }
  }

  const general = errors.imputation ?? errors.general ?? errors.item ?? errors.warehouse;
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t(
              mode === "issue"
                ? "workOrders.resources.issueTitle"
                : "workOrders.resources.returnTitle",
              {
                part: part.item_name ?? part.description,
              },
            )}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <Field id="part-stock-quantity" label={t("stock.quantity")} error={errors.quantity}>
            <Input
              id="part-stock-quantity"
              inputMode="decimal"
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
            />
          </Field>
          {general && (
            <p role="alert" className="text-sm text-destructive">
              {general}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={pending}>
              {t(mode === "issue" ? "workOrders.resources.issue" : "workOrders.resources.return")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Pièce à acheter : non stockée, ou stockée dont le disponible ne couvre pas le reste à sortir
 *  (le serveur vérifie, réservation comprise). */
function needsPurchase(part: Part): boolean {
  const remaining = Number(part.quantity_planned) - Number(part.quantity_used);
  if (remaining <= 0) return false;
  if (!part.is_stocked) return true;
  return Number(part.qty_reserved) + Number(part.qty_available ?? 0) < remaining;
}
