import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { MachineTemplate, TemplateStatus } from "./api";

const STATUS_CLASSES: Record<TemplateStatus, string> = {
  DRAFT: "bg-amber-500 text-white",
  ACTIVE: "bg-green-600 text-white",
  OBSOLETE: "bg-gray-400 text-white",
};

export function TemplateStatusBadge({ status }: { status: TemplateStatus }) {
  const { t } = useTranslation();
  return (
    <Badge className={cn("border-transparent", STATUS_CLASSES[status])}>
      {t(`templates.statuses.${status}`)}
    </Badge>
  );
}

/** « 1 sous-ensemble, 2 composants ». */
export function Composition({ template }: { template: MachineTemplate }) {
  const { t } = useTranslation();
  return (
    <span>
      {`${t("templates.subAssemblies", { count: template.sub_assembly_count })}, ${t(
        "templates.components",
        { count: template.component_count },
      )}`}
    </span>
  );
}
