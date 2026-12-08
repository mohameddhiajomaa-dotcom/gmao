import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useTerrain } from "./offline/context";
import { isIssue, type OutboxOp } from "./offline/db";
import { dateTime, number } from "./format";

type FieldConflict = { field: string; label: string; mine: string; server: string };
type Detail = { fields?: FieldConflict[]; available?: string; requested?: string };

function useSubject() {
  const { view } = useTerrain();
  return (op: OutboxOp) => {
    if (op.kind === "request.create") return String(op.payload.title ?? "");
    return view?.workOrders.find((wo) => wo.id === op.entity)?.code ?? "";
  };
}

function Issue({ op }: { op: OutboxOp }) {
  const { t, i18n } = useTranslation();
  const { resolve } = useTerrain();
  const subject = useSubject();
  const [quantity, setQuantity] = useState(String(op.payload.quantity ?? ""));
  const result = op.result;
  const detail = (result?.detail ?? {}) as Detail;
  const errors = Object.values(result?.errors ?? {}).flat();
  const title = `${t(`terrain.kinds.${op.kind}`)} · ${subject(op)}`;
  return (
    <li
      className="grid gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3"
      aria-label={title}
    >
      <div>
        <p className="text-sm font-semibold">{title}</p>
        <p className="text-xs text-muted-foreground">{dateTime(op.at, i18n.language)}</p>
      </div>
      {result?.message && <p className="text-sm">{result.message}</p>}
      {errors.length > 0 && (
        <ul className="list-disc pl-5 text-xs">
          {errors.map((error) => (
            <li key={error}>{error}</li>
          ))}
        </ul>
      )}
      {detail.fields && detail.fields.length > 0 && (
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-muted-foreground">
              <th className="py-1 pr-2 font-medium">{t("terrain.sync.field")}</th>
              <th className="py-1 pr-2 font-medium">{t("terrain.sync.mine")}</th>
              <th className="py-1 font-medium">{t("terrain.sync.server")}</th>
            </tr>
          </thead>
          <tbody>
            {detail.fields.map((field) => (
              <tr key={field.field} className="border-t align-top">
                <td className="py-1 pr-2">{field.label}</td>
                <td className="py-1 pr-2">{field.mine || "—"}</td>
                <td className="py-1">{field.server || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {detail.available !== undefined && (
        <p className="text-sm">
          {t("terrain.sync.stock", {
            available: number(detail.available),
            requested: number(detail.requested),
          })}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {detail.fields ? (
          <>
            <Button size="sm" onClick={() => void resolve(op.key, "force")}>
              {t("terrain.sync.keepMine")}
            </Button>
            <Button size="sm" variant="outline" onClick={() => void resolve(op.key, "abandon")}>
              {t("terrain.sync.keepServer")}
            </Button>
          </>
        ) : detail.available !== undefined ? (
          <>
            <Button
              size="sm"
              disabled={!(Number(detail.available) > 0)}
              onClick={() => void resolve(op.key, "partial")}
            >
              {t("terrain.sync.partial")}
            </Button>
            <div className="flex gap-2">
              <Input
                type="number"
                inputMode="decimal"
                className="h-8 w-24"
                aria-label={t("terrain.sync.newQuantity")}
                value={quantity}
                onChange={(event) => setQuantity(event.target.value)}
              />
              <Button
                size="sm"
                variant="outline"
                disabled={!(Number(quantity) > 0)}
                onClick={() => void resolve(op.key, { quantity: quantity.trim() })}
              >
                {t("terrain.sync.changeQuantity")}
              </Button>
            </div>
            <Button size="sm" variant="ghost" onClick={() => void resolve(op.key, "abandon")}>
              {t("terrain.sync.abandon")}
            </Button>
          </>
        ) : (
          <>
            <Button size="sm" onClick={() => void resolve(op.key, "retry")}>
              {t("terrain.sync.retry")}
            </Button>
            <Button size="sm" variant="outline" onClick={() => void resolve(op.key, "abandon")}>
              {t("terrain.sync.abandon")}
            </Button>
          </>
        )}
      </div>
    </li>
  );
}

/** Synchro (lot 26.3) : dernière synchro, saisies en attente, conflits et refus à régler. */
export function TerrainSyncPage() {
  const { t, i18n } = useTranslation();
  const terrain = useTerrain();
  const subject = useSubject();
  const pending = terrain.ops.filter((op) => op.status === "pending");
  const issues = terrain.ops.filter(isIssue);
  const photos = terrain.photos.filter((photo) => photo.status === "pending");
  const refused = terrain.photos.filter((photo) => photo.status === "rejected");
  const report = terrain.lastReport;
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-semibold">{t("terrain.sync.title")}</h1>
      <div className="grid gap-1 text-sm">
        <p>{terrain.online ? t("terrain.sync.online") : t("terrain.sync.offline")}</p>
        <p className="text-muted-foreground">
          {terrain.lastSync
            ? t("terrain.lastSync", { when: dateTime(terrain.lastSync, i18n.language) })
            : t("terrain.neverSynced")}
        </p>
        {report && report.sent > 0 && (
          <p className="text-muted-foreground">
            {t("terrain.sync.report", { applied: report.applied, issues: report.issues })}
          </p>
        )}
      </div>
      <Button
        size="lg"
        disabled={!terrain.online || terrain.syncing}
        onClick={() => void terrain.syncNow()}
      >
        <RefreshCw className={terrain.syncing ? "animate-spin" : ""} aria-hidden />
        {terrain.syncing ? t("terrain.sync.running") : t("terrain.sync.now")}
      </Button>

      <section
        aria-label={t("terrain.sync.issuesTitle", { count: issues.length + refused.length })}
        className="grid gap-2"
      >
        <h2 className="font-semibold">
          {t("terrain.sync.issuesTitle", { count: issues.length + refused.length })}
        </h2>
        {issues.length + refused.length === 0 && (
          <p className="text-sm text-muted-foreground">{t("terrain.sync.nothingToFix")}</p>
        )}
        <ul className="grid gap-2">
          {issues.map((op) => (
            <Issue key={op.key} op={op} />
          ))}
          {refused.map((photo) => (
            <li
              key={photo.key}
              className="grid gap-2 rounded-lg border border-amber-300 bg-amber-50 p-3"
            >
              <p className="text-sm">
                {t("terrain.photos.rejected", { message: photo.error ?? "" })}
              </p>
              <div className="flex gap-2">
                <Button size="sm" onClick={() => void terrain.resolvePhoto(photo.key, "retry")}>
                  {t("terrain.sync.retry")}
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => void terrain.resolvePhoto(photo.key, "abandon")}
                >
                  {t("terrain.sync.abandon")}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section
        aria-label={t("terrain.sync.pendingTitle", { count: pending.length + photos.length })}
        className="grid gap-2"
      >
        <h2 className="font-semibold">
          {t("terrain.sync.pendingTitle", { count: pending.length + photos.length })}
        </h2>
        {pending.length + photos.length === 0 && (
          <p className="text-sm text-muted-foreground">{t("terrain.sync.nothingPending")}</p>
        )}
        <ul className="grid gap-1 text-sm">
          {pending.map((op) => (
            <li key={op.key} className="flex justify-between gap-2 border-b py-1">
              <span>
                {t(`terrain.kinds.${op.kind}`)} · {subject(op)}
              </span>
              <span className="text-xs text-muted-foreground">
                {dateTime(op.at, i18n.language)}
              </span>
            </li>
          ))}
          {photos.length > 0 && (
            <li className="py-1 text-muted-foreground">
              {t("terrain.photos.count", { count: photos.length })}
            </li>
          )}
        </ul>
      </section>
    </div>
  );
}
