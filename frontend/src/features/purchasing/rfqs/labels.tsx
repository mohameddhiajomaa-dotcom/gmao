import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import type { InvitationStatus, QuoteStatus, RfqStatus } from "./api";

const RFQ_TONE: Record<RfqStatus, string> = {
  DRAFT: "bg-slate-100 text-slate-800",
  SENT: "bg-sky-100 text-sky-900",
  CLOSED: "bg-emerald-100 text-emerald-900",
  CANCELLED: "bg-slate-200 text-slate-600",
};

const INVITATION_TONE: Record<InvitationStatus, string> = {
  INVITED: "bg-amber-100 text-amber-900",
  RESPONDED: "bg-emerald-100 text-emerald-900",
  DECLINED: "bg-slate-200 text-slate-700",
};

const QUOTE_TONE: Record<QuoteStatus, string> = {
  RECEIVED: "bg-sky-100 text-sky-900",
  SELECTED: "bg-emerald-100 text-emerald-900",
  REJECTED: "bg-slate-200 text-slate-700",
};

function Pill({ tone, children }: { tone: string; children: React.ReactNode }) {
  return (
    <Badge variant="outline" className={`border-transparent ${tone}`}>
      {children}
    </Badge>
  );
}

export function RfqStatusBadge({ status }: { status: RfqStatus }) {
  const { t } = useTranslation();
  return <Pill tone={RFQ_TONE[status]}>{t(`purchasing.rfqs.statuses.${status}`)}</Pill>;
}

export function InvitationBadge({ status }: { status: InvitationStatus }) {
  const { t } = useTranslation();
  return <Pill tone={INVITATION_TONE[status]}>{t(`purchasing.rfqs.invitations.${status}`)}</Pill>;
}

export function QuoteStatusBadge({ status }: { status: QuoteStatus }) {
  const { t } = useTranslation();
  return <Pill tone={QUOTE_TONE[status]}>{t(`purchasing.rfqs.quoteStatuses.${status}`)}</Pill>;
}

/** Fournisseur « en évaluation » (consultable, à surveiller) ou bloqué. */
export function SupplierStatusHint({ status }: { status: string }) {
  const { t } = useTranslation();
  if (status === "UNDER_EVALUATION") {
    return <Pill tone="bg-amber-50 text-amber-800">{t("purchasing.rfqs.underEvaluation")}</Pill>;
  }
  if (status === "BLOCKED") {
    return <Pill tone="bg-red-100 text-red-900">{t("purchasing.rfqs.blocked")}</Pill>;
  }
  return null;
}
