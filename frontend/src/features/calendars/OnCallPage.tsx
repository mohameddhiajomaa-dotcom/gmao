import { ChevronLeft, ChevronRight, Phone, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { isApiError } from "@/lib/api/errors";
import { hasPerm } from "@/lib/auth/permissions";
import { useMe } from "@/lib/auth/session";
import { useCurrentSite } from "@/lib/current-site";
import {
  currentMonth,
  monthBounds,
  shiftMonth,
  telHref,
  useDeleteOnCall,
  useOnCallCurrent,
  useOnCallShifts,
} from "./api";
import { GenerateOnCallDialog } from "./GenerateOnCallDialog";

/** Personnel › Astreintes (SPEC 9.2, lot 13.2) : planning tournant et personne en cours. */
export function OnCallPage() {
  const { t, i18n } = useTranslation();
  const { data: me } = useMe();
  const [site] = useCurrentSite();
  const [month, setMonth] = useState(currentMonth);
  const { from, to } = monthBounds(month);
  const { data: current = [] } = useOnCallCurrent();
  const { data: shifts = [], isPending } = useOnCallShifts(site, from, to);
  const remove = useDeleteOnCall();
  const [generating, setGenerating] = useState(false);
  const writableSite = site ?? me?.sites[0]?.id ?? null;
  const canGenerate = hasPerm(me, "people.add_oncallshift", writableSite);
  const when = new Intl.DateTimeFormat(i18n.language, {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
  const monthLabel = new Intl.DateTimeFormat(i18n.language, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${month}-01T00:00:00Z`));
  const visible = current.filter((row) => !site || row.site === site);

  async function handleDelete(id: string) {
    try {
      await remove.mutateAsync(id);
      toast.success(t("onCall.deleted"));
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold">{t("onCall.title")}</h1>
        {canGenerate && writableSite && (
          <Button onClick={() => setGenerating(true)}>{t("onCall.generate")}</Button>
        )}
      </div>

      <section aria-label={t("onCall.now")} className="grid gap-3 sm:grid-cols-2">
        {visible.map((row) => (
          <div key={row.site} className="rounded-lg border p-4">
            <p className="text-sm text-muted-foreground">
              {t("onCall.nowOn", { site: row.site_name })}
            </p>
            {row.shift ? (
              <>
                <p className="text-lg font-semibold">{row.shift.employee_name}</p>
                {row.shift.phone && (
                  <a
                    href={telHref(row.shift.phone)}
                    className="inline-flex items-center gap-1 font-mono underline"
                  >
                    <Phone className="size-4" aria-hidden />
                    {row.shift.phone}
                  </a>
                )}
                <p className="text-sm text-muted-foreground">
                  {t("onCall.until", { date: when.format(new Date(row.shift.ends_at)) })}
                </p>
              </>
            ) : (
              <p className="text-sm">{t("onCall.nobody")}</p>
            )}
          </div>
        ))}
      </section>

      <section className="grid gap-3" aria-labelledby="on-call-planning">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="on-call-planning" className="text-lg font-medium">
            {t("onCall.planning")}
          </h2>
          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="icon"
              aria-label={t("calendars.previousMonth")}
              onClick={() => setMonth((value) => shiftMonth(value, -1))}
            >
              <ChevronLeft className="size-4" aria-hidden />
            </Button>
            <span className="min-w-32 text-center text-sm font-medium capitalize">
              {monthLabel}
            </span>
            <Button
              variant="ghost"
              size="icon"
              aria-label={t("calendars.nextMonth")}
              onClick={() => setMonth((value) => shiftMonth(value, 1))}
            >
              <ChevronRight className="size-4" aria-hidden />
            </Button>
          </div>
        </div>
        {isPending ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : shifts.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("onCall.empty")}</p>
        ) : (
          <div className="max-w-4xl rounded-md border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("onCall.person")}</TableHead>
                  <TableHead>{t("onCall.from")}</TableHead>
                  <TableHead>{t("onCall.to")}</TableHead>
                  <TableHead>{t("onCall.phone")}</TableHead>
                  <TableHead className="w-12" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {shifts.map((row) => (
                  <TableRow key={row.id} className={row.is_current ? "bg-muted/50" : undefined}>
                    <TableCell className="font-medium">{row.employee_name}</TableCell>
                    <TableCell>{when.format(new Date(row.starts_at))}</TableCell>
                    <TableCell>{when.format(new Date(row.ends_at))}</TableCell>
                    <TableCell className="font-mono">{row.phone}</TableCell>
                    <TableCell>
                      {hasPerm(me, "people.delete_oncallshift", row.site) && (
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t("onCall.delete", { name: row.employee_name })}
                          onClick={() => void handleDelete(row.id)}
                        >
                          <Trash2 className="size-4" aria-hidden />
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </section>

      {generating && writableSite && (
        <GenerateOnCallDialog
          site={writableSite}
          onOpenChange={(open) => !open && setGenerating(false)}
        />
      )}
    </div>
  );
}
