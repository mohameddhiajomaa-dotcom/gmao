import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { ScoringForm } from "@/features/purchasing/ScoringPage";
import { useItemScoring, useItemScoringPreview, useSaveItemScoring } from "./classification-api";

/** Pondération des six critères de classification des articles (AHP). */
export function ItemScoringPage() {
  const { t } = useTranslation();
  const { data } = useItemScoring();
  const save = useSaveItemScoring();
  return (
    <div className="grid gap-4">
      <Link to="/stock/classification" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("classification.title")}
      </Link>
      <div>
        <h1 className="text-2xl font-semibold">{t("classification.weightsTitle")}</h1>
        <p className="text-sm text-muted-foreground">{t("classification.weightsSubtitle")}</p>
      </div>
      {data ? (
        <ScoringForm
          key={data.updated_at}
          scoring={data}
          criterionLabel={(code) => t(`classification.criteria.${code}`)}
          usePreview={useItemScoringPreview}
          onSave={save.mutateAsync}
          saving={save.isPending}
        />
      ) : (
        <p className="text-muted-foreground">{t("common.loading")}</p>
      )}
    </div>
  );
}
