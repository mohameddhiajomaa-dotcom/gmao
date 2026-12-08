import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { formatTimestamp } from "@/features/audit/format";
import { formatAmount } from "@/features/kpis/format";
import { useMe } from "@/lib/auth/session";
import { NonConformityDialog, NonConformityStatusBadge } from "./NonConformityDialog";
import {
  NC_TYPES,
  useNonConformities,
  type NonConformityParams,
  type NonConformityStatus,
  type NonConformityType,
} from "./receipts-api";

const STATUSES: NonConformityStatus[] = ["OPEN", "CLAIMED", "RETURNED", "CLOSED"];

/** Non-conformités des réceptions (SPEC 11.6) ; `?nc=<id>` ouvre la fiche (lien de notification). */
export function NonConformitiesPage({ openId }: { openId?: string }) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const navigate = useNavigate();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const [params, setParams] = useState<NonConformityParams>({ page: 1 });
  const { data } = useNonConformities(params);
  const rows = data?.results ?? [];
  const title = t("purchasing.nonconformities.title");
  const open = (id: string | undefined) =>
    void navigate({ to: "/purchasing/non-conformities", search: id ? { nc: id } : {} });

  return (
    <div className="grid gap-4">
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p className="text-sm text-muted-foreground">{t("purchasing.nonconformities.subtitle")}</p>
      </div>
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <NativeSelect
          aria-label={t("purchasing.nonconformities.status")}
          value={params.status ?? ""}
          onChange={(event) =>
            setParams({
              ...params,
              status: event.target.value as NonConformityStatus | "",
              page: 1,
            })
          }
        >
          <NativeSelectOption value="">
            {t("purchasing.nonconformities.allStatuses")}
          </NativeSelectOption>
          {STATUSES.map((status) => (
            <NativeSelectOption key={status} value={status}>
              {t(`purchasing.nonconformities.statuses.${status}`)}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <NativeSelect
          aria-label={t("purchasing.nonconformities.type")}
          value={params.nc_type ?? ""}
          onChange={(event) =>
            setParams({ ...params, nc_type: event.target.value as NonConformityType | "", page: 1 })
          }
        >
          <NativeSelectOption value="">
            {t("purchasing.nonconformities.allTypes")}
          </NativeSelectOption>
          {NC_TYPES.map((type) => (
            <NativeSelectOption key={type} value={type}>
              {t(`purchasing.nonconformities.types.${type}`)}
            </NativeSelectOption>
          ))}
        </NativeSelect>
        <Input
          className="w-60"
          aria-label={t("common.search")}
          placeholder={t("purchasing.nonconformities.searchHint")}
          value={params.search ?? ""}
          onChange={(event) => setParams({ ...params, search: event.target.value, page: 1 })}
        />
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label={title}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("purchasing.nonconformities.code")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.nonconformities.createdAt")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.order")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.orders.supplier")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.nonconformities.item")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.nonconformities.quantity")}
              </th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.nonconformities.type")}</th>
              <th className="py-1 font-medium">{t("purchasing.nonconformities.status")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={8} className="py-3 text-muted-foreground">
                  {t("purchasing.nonconformities.empty")}
                </td>
              </tr>
            )}
            {rows.map((nc) => (
              <tr key={nc.id} className="border-b tabular-nums">
                <td className="py-1 pr-3">
                  <Button
                    variant="link"
                    className="h-auto p-0 font-mono"
                    onClick={() => open(nc.id)}
                  >
                    {nc.code}
                  </Button>
                </td>
                <td className="py-1 pr-3">{formatTimestamp(nc.created_at, language, timeZone)}</td>
                <td className="py-1 pr-3 font-mono">{nc.order_code}</td>
                <td className="py-1 pr-3">{nc.supplier_name}</td>
                <td className="py-1 pr-3">
                  {nc.item_code && <span className="font-mono">{nc.item_code}</span>} {nc.item_name}
                </td>
                <td className="py-1 pr-3 text-right">{formatAmount(nc.quantity, language)}</td>
                <td className="py-1 pr-3">{t(`purchasing.nonconformities.types.${nc.nc_type}`)}</td>
                <td className="py-1">
                  <NonConformityStatusBadge status={nc.status ?? "OPEN"} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data && data.count > rows.length && (
        <div className="flex gap-2 text-sm">
          <Button
            variant="ghost"
            size="sm"
            disabled={!data.previous}
            onClick={() => setParams({ ...params, page: (params.page ?? 1) - 1 })}
          >
            {t("common.previous")}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            disabled={!data.next}
            onClick={() => setParams({ ...params, page: (params.page ?? 1) + 1 })}
          >
            {t("common.next")}
          </Button>
        </div>
      )}
      {openId && <NonConformityDialog id={openId} onClose={() => open(undefined)} />}
    </div>
  );
}
