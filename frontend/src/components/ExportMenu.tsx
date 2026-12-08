import { Download } from "lucide-react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { isApiError } from "@/lib/api/errors";
import { downloadFile } from "@/lib/api/files";

type Props = {
  /** Chemin de l'export, ex. `/api/v1/companies/export/`. */
  path: string;
  /** Nom de fichier de repli (sans extension). */
  name: string;
  /** Filtres de la liste, envoyés tels quels (valeurs vides ignorées). */
  params?: Record<string, string | undefined>;
};

/** Bouton « Exporter » : la liste filtrée en Excel ou en CSV. */
export function ExportMenu({ path, name, params = {} }: Props) {
  const { t } = useTranslation();

  async function run(fileFormat: "xlsx" | "csv") {
    const query = Object.fromEntries(Object.entries(params).filter(([, value]) => value));
    try {
      await downloadFile(path, `${name}.${fileFormat}`, { ...query, file_format: fileFormat });
    } catch (error) {
      toast.error(isApiError(error) ? error.detail : t("common.unexpectedError"));
    }
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline">
          <Download className="size-4" aria-hidden />
          {t("export.button")}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <DropdownMenuItem onSelect={() => void run("xlsx")}>{t("export.xlsx")}</DropdownMenuItem>
        <DropdownMenuItem onSelect={() => void run("csv")}>{t("export.csv")}</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
