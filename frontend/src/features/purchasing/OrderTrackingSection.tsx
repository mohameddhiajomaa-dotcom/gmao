import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { formatTimestamp } from "@/features/audit/format";
import { formatAmount } from "@/features/kpis/format";
import { useMe } from "@/lib/auth/session";
import { formatDay } from "@/lib/format";
import type { PurchaseOrder, PurchaseOrderLine } from "./api";
import { DelayBadges, TrackingStatusBadge } from "./labels";
import { lineName } from "./format";
import { errorMessage } from "./messages";
import {
  useAddFollowUp,
  useConfirmOrder,
  useFollowUps,
  useRemindOrder,
  useRescheduleLine,
  type FollowUpChannel,
} from "./tracking-api";

const OPEN = ["SENT", "CONFIRMED", "PARTIALLY_RECEIVED"];
const CHANNELS: FollowUpChannel[] = ["PHONE", "EMAIL", "VISIT", "OTHER"];

function day(value: string | null | undefined, language: string): string {
  return value ? formatDay(value, language) : "—";
}

/** Accusé de réception et relance : bandeau de la fiche BC envoyée. */
export function OrderTrackingBar({
  order,
  canChange,
}: {
  order: PurchaseOrder;
  canChange: boolean;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const [confirming, setConfirming] = useState(false);
  const [reminding, setReminding] = useState(false);
  const open = OPEN.includes(order.status);
  const unpromised = order.lines.filter(
    (line) => !line.promised_on && Number(line.quantity_received) < Number(line.quantity_ordered),
  );

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-sm">
      <p className="text-muted-foreground">
        {order.confirmed_at
          ? t("purchasing.tracking.confirmedShown", {
              ref: order.supplier_order_ref || "—",
              date: formatTimestamp(order.confirmed_at, language, timeZone),
            })
          : t("purchasing.tracking.notConfirmed")}
      </p>
      {canChange && open && (
        <div className="flex flex-wrap gap-2">
          {unpromised.length > 0 && (
            <Button variant="outline" onClick={() => setConfirming(true)}>
              {t("purchasing.tracking.confirm")}
            </Button>
          )}
          <Button variant="outline" onClick={() => setReminding(true)}>
            {t("purchasing.tracking.remind")}
          </Button>
        </div>
      )}
      {confirming && (
        <ConfirmDialog order={order} lines={unpromised} onClose={() => setConfirming(false)} />
      )}
      {reminding && <RemindDialog order={order} onClose={() => setReminding(false)} />}
    </div>
  );
}

function ConfirmDialog({
  order,
  lines,
  onClose,
}: {
  order: PurchaseOrder;
  lines: PurchaseOrderLine[];
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const confirm = useConfirmOrder(order.id);
  const [reference, setReference] = useState(order.supplier_order_ref ?? "");
  const [dates, setDates] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const dated = lines.filter((line) => dates[line.id]);
    if (dated.length === 0) {
      setError(t("purchasing.tracking.promiseRequired"));
      return;
    }
    setError(null);
    try {
      await confirm.mutateAsync({
        supplier_order_ref: reference.trim(),
        lines: dated.map((line) => ({ id: line.id, promised_on: dates[line.id] })),
      });
      toast.success(t("purchasing.tracking.confirmed"));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{t("purchasing.tracking.confirmTitle", { code: order.code })}</DialogTitle>
            <DialogDescription>{t("purchasing.tracking.confirmHint")}</DialogDescription>
          </DialogHeader>
          <Field id="confirm-ref" label={t("purchasing.tracking.supplierOrderRef")}>
            <Input
              id="confirm-ref"
              value={reference}
              maxLength={60}
              onChange={(event) => setReference(event.target.value)}
            />
          </Field>
          {lines.map((line) => (
            <Field
              key={line.id}
              id={`promise-${line.id}`}
              label={t("purchasing.tracking.promisedOf", { line: lineName(line) })}
            >
              <Input
                id={`promise-${line.id}`}
                type="date"
                value={dates[line.id] ?? ""}
                onChange={(event) => setDates({ ...dates, [line.id]: event.target.value })}
              />
            </Field>
          ))}
          {error && <p className="text-sm text-destructive">{error}</p>}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={confirm.isPending}>
              {t("purchasing.tracking.confirmSubmit")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function RemindDialog({ order, onClose }: { order: PurchaseOrder; onClose: () => void }) {
  const { t } = useTranslation();
  const remind = useRemindOrder(order.id);
  const [comment, setComment] = useState("");
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {t("purchasing.tracking.remindTitle", { supplier: order.supplier_name })}
          </DialogTitle>
          <DialogDescription>{t("purchasing.tracking.remindDescription")}</DialogDescription>
        </DialogHeader>
        <ul className="font-mono text-sm">
          {order.recipients.map((address) => (
            <li key={address}>{address}</li>
          ))}
        </ul>
        <Field id="remind-comment" label={t("purchasing.tracking.remindComment")}>
          <Textarea
            id="remind-comment"
            value={comment}
            onChange={(event) => setComment(event.target.value)}
          />
        </Field>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button
            disabled={remind.isPending || order.recipients.length === 0}
            onClick={() =>
              remind
                .mutateAsync(comment.trim())
                .then(() => {
                  toast.success(t("purchasing.tracking.reminded"));
                  onClose();
                })
                .catch((failure) => toast.error(errorMessage(failure, t("common.unexpectedError"))))
            }
          >
            {t("purchasing.tracking.remindConfirm")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Suivi ligne par ligne d'un BC envoyé : dates, statut, retard, risque, report. */
export function TrackingLinesTable({
  order,
  canChange,
}: {
  order: PurchaseOrder;
  canChange: boolean;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const [rescheduling, setRescheduling] = useState<PurchaseOrderLine | null>(null);
  const open = OPEN.includes(order.status);
  return (
    <section className="grid gap-2">
      <h2 className="text-lg font-semibold">{t("purchasing.tracking.linesTitle")}</h2>
      <div className="overflow-x-auto">
        <table className="w-full text-sm" aria-label={t("purchasing.tracking.linesTitle")}>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              <th className="py-1 pr-3 font-medium">{t("purchasing.orders.item")}</th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.orders.quantity")}
              </th>
              <th className="py-1 pr-3 text-right font-medium">
                {t("purchasing.orders.received")}
              </th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.promised")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.expected")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.tracking")}</th>
              <th className="py-1 pr-3 font-medium">{t("purchasing.tracking.nextReminder")}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {order.lines.map((line) => {
              const pending = Number(line.quantity_received) < Number(line.quantity_ordered);
              return (
                <tr key={line.id} className="border-b tabular-nums">
                  <td className="py-1 pr-3">{lineName(line)}</td>
                  <td className="py-1 pr-3 text-right">
                    {formatAmount(line.quantity_ordered, language)}
                  </td>
                  <td className="py-1 pr-3 text-right">
                    {formatAmount(line.quantity_received, language)}
                  </td>
                  <td className="py-1 pr-3">
                    {day(line.promised_on, language)}
                    {line.reschedule_count > 0 && (
                      <span className="block text-xs text-muted-foreground">
                        {t("purchasing.tracking.initialPromise", {
                          date: day(line.initial_promised_on, language),
                          count: line.reschedule_count,
                        })}
                      </span>
                    )}
                  </td>
                  <td className="py-1 pr-3">{day(line.expected_on, language)}</td>
                  <td className="py-1 pr-3">
                    <div className="flex flex-wrap gap-1">
                      <TrackingStatusBadge status={line.tracking_status} />
                      <DelayBadges lateDays={line.late_days} atRisk={line.is_at_risk} />
                    </div>
                  </td>
                  <td className="py-1 pr-3">{day(line.next_reminder_on, language)}</td>
                  <td className="py-1 text-right">
                    {canChange && open && pending && line.promised_on && (
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={t("purchasing.tracking.rescheduleOf", { line: lineName(line) })}
                        onClick={() => setRescheduling(line)}
                      >
                        {t("purchasing.tracking.reschedule")}
                      </Button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {rescheduling && (
        <RescheduleDialog
          orderId={order.id}
          line={rescheduling}
          onClose={() => setRescheduling(null)}
        />
      )}
    </section>
  );
}

function RescheduleDialog({
  orderId,
  line,
  onClose,
}: {
  orderId: string;
  line: PurchaseOrderLine;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const reschedule = useRescheduleLine(orderId);
  const [date, setDate] = useState("");
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<{ date?: string; reason?: string; form?: string }>({});

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const found: typeof errors = {};
    if (!date) found.date = t("purchasing.tracking.dateRequired");
    if (!reason.trim()) found.reason = t("purchasing.tracking.reasonRequired");
    setErrors(found);
    if (found.date || found.reason) return;
    try {
      await reschedule.mutateAsync({
        lineId: line.id,
        body: { new_promised_on: date, reason: reason.trim() },
      });
      toast.success(t("purchasing.tracking.rescheduled"));
      onClose();
    } catch (failure) {
      setErrors({ form: errorMessage(failure, t("common.unexpectedError")) });
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>
              {t("purchasing.tracking.rescheduleTitle", { line: lineName(line) })}
            </DialogTitle>
          </DialogHeader>
          <Field id="reschedule-date" label={t("purchasing.tracking.newDate")} error={errors.date}>
            <Input
              id="reschedule-date"
              type="date"
              value={date}
              onChange={(event) => setDate(event.target.value)}
            />
          </Field>
          <Field
            id="reschedule-reason"
            label={t("purchasing.tracking.reason")}
            error={errors.reason}
          >
            <Textarea
              id="reschedule-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </Field>
          {errors.form && <p className="text-sm text-destructive">{errors.form}</p>}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={reschedule.isPending}>
              {t("purchasing.tracking.reschedule")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Journal de suivi : envois, accusés, relances, reports, expéditions, réceptions. */
export function FollowUpJournal({
  order,
  canChange,
}: {
  order: PurchaseOrder;
  canChange: boolean;
}) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const { data: events = [] } = useFollowUps(order.id);
  const [noting, setNoting] = useState(false);
  const title = t("purchasing.tracking.journal");
  return (
    <section className="grid gap-2">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{title}</h2>
        {canChange && order.status !== "DRAFT" && (
          <Button variant="outline" size="sm" onClick={() => setNoting(true)}>
            {t("purchasing.tracking.addNote")}
          </Button>
        )}
      </div>
      {events.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("purchasing.tracking.journalEmpty")}</p>
      ) : (
        <ul aria-label={title} className="grid gap-2 text-sm">
          {events.map((event) => (
            <li key={event.id} className="rounded-md border p-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">
                  {t(`purchasing.tracking.events.${event.event_type}`)}
                </span>
                {event.is_automatic && (
                  <span className="text-xs text-muted-foreground">
                    {t("purchasing.tracking.automatic")}
                  </span>
                )}
                {event.channel && (
                  <span className="text-xs text-muted-foreground">
                    {t(`purchasing.tracking.channels.${event.channel}`)}
                  </span>
                )}
                {event.line_label && <span className="font-mono text-xs">{event.line_label}</span>}
                <span className="ml-auto text-xs text-muted-foreground">
                  {formatTimestamp(event.occurred_at, language, timeZone)}
                  {event.author_name ? ` · ${event.author_name}` : ""}
                </span>
              </div>
              {(event.old_date || event.new_date) && (
                <p>
                  {day(event.old_date, language)} → {day(event.new_date, language)}
                </p>
              )}
              {event.comment && <p className="whitespace-pre-line">{event.comment}</p>}
            </li>
          ))}
        </ul>
      )}
      {noting && <NoteDialog order={order} onClose={() => setNoting(false)} />}
    </section>
  );
}

function NoteDialog({ order, onClose }: { order: PurchaseOrder; onClose: () => void }) {
  const { t } = useTranslation();
  const add = useAddFollowUp(order.id);
  const [kind, setKind] = useState<"NOTE" | "REMINDER">("NOTE");
  const [channel, setChannel] = useState<FollowUpChannel>("PHONE");
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!comment.trim()) {
      setError(t("purchasing.tracking.commentRequired"));
      return;
    }
    try {
      await add.mutateAsync({ event_type: kind, channel, comment: comment.trim() });
      toast.success(t("purchasing.tracking.noteAdded"));
      onClose();
    } catch (failure) {
      setError(errorMessage(failure, t("common.unexpectedError")));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>{t("purchasing.tracking.noteTitle")}</DialogTitle>
          </DialogHeader>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field id="note-kind" label={t("purchasing.tracking.noteType")}>
              <NativeSelect
                id="note-kind"
                value={kind}
                onChange={(event) => setKind(event.target.value as "NOTE" | "REMINDER")}
              >
                <NativeSelectOption value="NOTE">
                  {t("purchasing.tracking.events.NOTE")}
                </NativeSelectOption>
                <NativeSelectOption value="REMINDER">
                  {t("purchasing.tracking.events.REMINDER")}
                </NativeSelectOption>
              </NativeSelect>
            </Field>
            <Field id="note-channel" label={t("purchasing.tracking.channel")}>
              <NativeSelect
                id="note-channel"
                value={channel}
                onChange={(event) => setChannel(event.target.value as FollowUpChannel)}
              >
                {CHANNELS.map((value) => (
                  <NativeSelectOption key={value} value={value}>
                    {t(`purchasing.tracking.channels.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          </div>
          <Field
            id="note-comment"
            label={t("purchasing.tracking.comment")}
            error={error ?? undefined}
          >
            <Textarea
              id="note-comment"
              value={comment}
              onChange={(event) => setComment(event.target.value)}
            />
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={add.isPending}>
              {t("purchasing.tracking.noteSubmit")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
