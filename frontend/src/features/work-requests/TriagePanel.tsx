import { Link, useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Field } from "@/components/form/Field";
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
import { Textarea } from "@/components/ui/textarea";
import { DocumentsPanel } from "@/features/attachments/DocumentsPanel";
import { formatTimestamp } from "@/features/audit/format";
import { useEmployeeOptions } from "@/features/employees/api";
import { useTeams } from "@/features/teams/api";
import { useLookupOptions, useWorkOrders } from "@/features/work-orders/api";
import { isApiError } from "@/lib/api/errors";
import { useMe } from "@/lib/auth/session";
import {
  proposedPriority,
  useConvertRequest,
  useMergeRequest,
  useRejectRequest,
  useSimilarRequests,
  type WorkRequest,
} from "./api";
import { UrgencyBadge } from "./labels";

type Props = { request: WorkRequest; openRequests: WorkRequest[]; onDone: () => void };
type Action = "reject" | "merge" | "convert" | null;

function failed(error: unknown, fallback: string) {
  toast.error(isApiError(error) ? error.detail : fallback);
}

/** DI sélectionnée dans la boîte de tri : détail, photos, DI similaires, OT récents, actions. */
export function TriagePanel({ request, openRequests, onDone }: Props) {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [action, setAction] = useState<Action>(null);
  const { data: similar = [] } = useSimilarRequests(request.id);
  const machineId = request.machine?.id ?? request.asset ?? undefined;
  const { data: recent } = useWorkOrders(
    { asset: machineId, pageSize: 5, ordering: "-created_at" },
    Boolean(machineId),
  );
  const language = i18n.resolvedLanguage ?? "fr";
  const timeZone = me?.organisation?.timezone ?? "Africa/Tunis";
  const close = () => setAction(null);

  return (
    <section
      aria-labelledby="triage-title"
      className="grid content-start gap-4 rounded-lg border p-4"
    >
      <div className="grid gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <h2 id="triage-title" className="text-lg font-semibold">
            <span className="font-mono text-muted-foreground">{request.code}</span> {request.title}
          </h2>
          <UrgencyBadge urgency={request.urgency ?? "NORMAL"} />
        </div>
        <p className="text-sm text-muted-foreground">
          {[
            request.asset_code && `${request.asset_code} · ${request.asset_name}`,
            request.location_name,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
        <p className="text-sm text-muted-foreground">
          {request.requested_by_name} · {formatTimestamp(request.requested_at, language, timeZone)}
          {request.production_stopped && ` · ${t("workRequests.productionStopped")}`}
        </p>
        {request.description && (
          <p className="whitespace-pre-line text-sm">{request.description}</p>
        )}
      </div>
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => setAction("convert")}>{t("workRequests.convert")}</Button>
        <Button variant="outline" onClick={() => setAction("merge")}>
          {t("workRequests.merge")}
        </Button>
        <Button variant="outline" onClick={() => setAction("reject")}>
          {t("workRequests.reject")}
        </Button>
      </div>
      <div className="grid gap-2">
        <h3 className="text-sm font-semibold">{t("workRequests.photos")}</h3>
        <DocumentsPanel target={`work.workrequest:${request.id}`} canEdit={false} />
      </div>
      <div className="grid gap-1">
        <h3 className="text-sm font-semibold">{t("workRequests.similar")}</h3>
        {similar.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("workRequests.noSimilar")}</p>
        ) : (
          <ul className="grid gap-1 text-sm">
            {similar.map((row) => (
              <li key={row.id}>
                <span className="font-mono">{row.code}</span> · {row.title}
                {row.work_order_code && ` (${row.work_order_code})`}
              </li>
            ))}
          </ul>
        )}
      </div>
      {machineId && (
        <div className="grid gap-1">
          <h3 className="text-sm font-semibold">{t("workRequests.recentWorkOrders")}</h3>
          {(recent?.results.length ?? 0) === 0 ? (
            <p className="text-sm text-muted-foreground">{t("workRequests.noRecent")}</p>
          ) : (
            <ul className="grid gap-1 text-sm">
              {recent?.results.map((wo) => (
                <li key={wo.id}>
                  <Link
                    to="/work-orders/$workOrderId"
                    params={{ workOrderId: wo.id }}
                    className="font-mono hover:underline"
                  >
                    {wo.code}
                  </Link>{" "}
                  · {wo.title} · {wo.status.label}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {action === "reject" && <RejectDialog request={request} onClose={close} onDone={onDone} />}
      {action === "merge" && (
        <MergeDialog
          request={request}
          candidates={[...similar, ...openRequests].filter(
            (row, index, all) =>
              row.id !== request.id &&
              row.site === request.site &&
              all.findIndex((other) => other.id === row.id) === index,
          )}
          onClose={close}
          onDone={onDone}
        />
      )}
      {action === "convert" && <ConvertDialog request={request} onClose={close} />}
    </section>
  );
}

function RejectDialog({
  request,
  onClose,
  onDone,
}: {
  request: WorkRequest;
  onClose: () => void;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const reject = useRejectRequest();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!reason.trim()) {
      setError(t("workRequests.reasonRequired"));
      return;
    }
    try {
      await reject.mutateAsync({ id: request.id, reason: reason.trim() });
      toast.success(t("workRequests.rejected", { code: request.code }));
      onClose();
      onDone();
    } catch (failure) {
      failed(failure, t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("workRequests.rejectTitle", { code: request.code })}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <Field id="reject-reason" label={t("workRequests.reason")} error={error ?? undefined}>
            <Textarea
              id="reject-reason"
              rows={3}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" variant="destructive" disabled={reject.isPending}>
              {t("workRequests.rejectAction")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function MergeDialog({
  request,
  candidates,
  onClose,
  onDone,
}: {
  request: WorkRequest;
  candidates: WorkRequest[];
  onClose: () => void;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const merge = useMergeRequest();
  const [into, setInto] = useState(candidates[0]?.id ?? "");

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!into) return;
    try {
      await merge.mutateAsync({ id: request.id, into });
      toast.success(t("workRequests.merged", { code: request.code }));
      onClose();
      onDone();
    } catch (failure) {
      failed(failure, t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("workRequests.mergeTitle", { code: request.code })}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          {candidates.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t("workRequests.noMergeTarget")}</p>
          ) : (
            <Field id="merge-into" label={t("workRequests.mergeInto")}>
              <NativeSelect
                id="merge-into"
                className="w-full"
                value={into}
                onChange={(event) => setInto(event.target.value)}
              >
                {candidates.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.code} · {row.title}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={!into || merge.isPending}>
              {t("workRequests.merge")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ConvertDialog({ request, onClose }: { request: WorkRequest; onClose: () => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const convert = useConvertRequest();
  const { data: types = [] } = useLookupOptions("wo_type");
  const { data: teams = [] } = useTeams(request.site);
  const { data: employees = [] } = useEmployeeOptions(request.site);
  const [title, setTitle] = useState(request.title);
  const [priority, setPriority] = useState(String(proposedPriority(request)));
  const [woType, setWoType] = useState("");
  const [team, setTeam] = useState("");
  const [lead, setLead] = useState("");
  const [dueDate, setDueDate] = useState("");

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    try {
      const created = await convert.mutateAsync({
        id: request.id,
        body: {
          title: title.trim() || request.title,
          priority: Number(priority),
          wo_type: woType || undefined,
          team: team || undefined,
          lead_employee: lead || undefined,
          due_date: dueDate ? new Date(dueDate).toISOString() : undefined,
        },
      });
      toast.success(t("workRequests.converted", { code: created.code }));
      onClose();
      await navigate({ to: "/work-orders/$workOrderId", params: { workOrderId: created.id } });
    } catch (failure) {
      failed(failure, t("common.unexpectedError"));
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{t("workRequests.convertTitle", { code: request.code })}</DialogTitle>
        </DialogHeader>
        <form onSubmit={onSubmit} noValidate className="grid gap-4">
          <Field id="convert-title" label={t("workRequests.titleField")}>
            <Input
              id="convert-title"
              maxLength={200}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="convert-priority" label={t("workOrders.priority")}>
              <NativeSelect
                id="convert-priority"
                className="w-full"
                value={priority}
                onChange={(event) => setPriority(event.target.value)}
              >
                {[1, 2, 3, 4, 5].map((value) => (
                  <NativeSelectOption key={value} value={String(value)}>
                    {t(`workOrders.priorities.${value}`)}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="convert-type" label={t("workOrders.type")}>
              <NativeSelect
                id="convert-type"
                className="w-full"
                value={woType}
                onChange={(event) => setWoType(event.target.value)}
              >
                <NativeSelectOption value="">
                  {t("workOrders.defaultCorrective")}
                </NativeSelectOption>
                {types.map((type) => (
                  <NativeSelectOption key={type.id} value={type.id}>
                    {type.label_fr}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="convert-team" label={t("workOrders.team")}>
              <NativeSelect
                id="convert-team"
                className="w-full"
                value={team}
                onChange={(event) => setTeam(event.target.value)}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {teams.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="convert-lead" label={t("workOrders.lead")}>
              <NativeSelect
                id="convert-lead"
                className="w-full"
                value={lead}
                onChange={(event) => setLead(event.target.value)}
              >
                <NativeSelectOption value="">—</NativeSelectOption>
                {employees.map((row) => (
                  <NativeSelectOption key={row.id} value={row.id}>
                    {row.full_name}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </Field>
            <Field id="convert-due" label={t("workOrders.dueDate")}>
              <Input
                id="convert-due"
                type="datetime-local"
                value={dueDate}
                onChange={(event) => setDueDate(event.target.value)}
              />
            </Field>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={convert.isPending}>
              {t("workRequests.createWorkOrder")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
