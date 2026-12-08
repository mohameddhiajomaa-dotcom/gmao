import { Link, useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useReferenceSearch, type ItemCriticality, type ReferenceSearchResult } from "./api";
import { ItemCriticalityBadge } from "./labels";

/** Champ « Rechercher une référence » : ouvre la page de recherche avec la référence. */
export function ReferenceSearchField({
  initial = "",
  compact = false,
}: {
  initial?: string;
  /** Variante d'en-tête (bloc 5.1) : sans libellé visible, sur une ligne. */
  compact?: boolean;
}) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [text, setText] = useState(initial);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    const ref = text.trim();
    if (ref) void navigate({ to: "/items/by-reference", search: { ref } });
  }

  if (compact)
    return (
      <form onSubmit={onSubmit} className="flex items-center gap-1" role="search">
        <Input
          id="reference-search"
          type="search"
          className="h-9 w-56"
          aria-label={t("items.byReference.field")}
          placeholder={t("items.byReference.placeholder")}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <Button type="submit" variant="outline" size="sm">
          {t("items.byReference.search")}
        </Button>
      </form>
    );
  return (
    <form onSubmit={onSubmit} className="flex max-w-xl items-end gap-2" role="search">
      <div className="grid flex-1 gap-1.5">
        <Label htmlFor="reference-search">{t("items.byReference.field")}</Label>
        <Input
          id="reference-search"
          type="search"
          placeholder={t("items.byReference.placeholder")}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </div>
      <Button type="submit" variant="outline">
        {t("items.byReference.search")}
      </Button>
    </form>
  );
}

/** Recherche croisée (SPEC 10.1) : l'article, la référence trouvée, ses autres références et
 * ses équivalents. Les prix comparés arrivent avec les conditions d'achat (phase 2A). */
export function ReferenceSearchPage({ reference }: { reference: string }) {
  const { t } = useTranslation();
  const { data: results = [], isFetching } = useReferenceSearch(reference);
  return (
    <div className="grid gap-4">
      <Link to="/items" className="text-sm text-muted-foreground hover:underline">
        ‹ {t("items.title")}
      </Link>
      <h1 className="text-2xl font-semibold">{t("items.byReference.title")}</h1>
      <ReferenceSearchField key={reference} initial={reference} />
      <p className="text-sm text-muted-foreground">{t("items.byReference.pricesLater")}</p>
      {reference &&
        (isFetching && results.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : results.length === 0 ? (
          <p className="text-sm">{t("items.byReference.none")}</p>
        ) : (
          <div className="grid gap-3">
            {results.map((result) => (
              <ResultCard key={result.item.id} result={result} />
            ))}
          </div>
        ))}
    </div>
  );
}

function ResultCard({ result }: { result: ReferenceSearchResult }) {
  const { t } = useTranslation();
  const { item, matched } = result;
  return (
    <article className="grid gap-3 rounded-md border p-4">
      <div className="flex flex-wrap items-center gap-3">
        <Link
          to="/items/$itemId"
          params={{ itemId: item.id }}
          className="font-medium hover:underline"
        >
          <span className="font-mono">{item.code}</span> · {item.name}
        </Link>
        <ItemCriticalityBadge criticality={(item.criticality ?? "STANDARD") as ItemCriticality} />
      </div>
      <p className="text-sm">
        {matched
          ? t("items.byReference.matched", {
              type: t(`items.references.types.${matched.reference_type}`),
              company: matched.company_name,
              reference: matched.reference,
            })
          : t("items.byReference.matchedCode")}
      </p>
      {result.references.length > 0 && (
        <div className="grid gap-1">
          <h2 className="text-sm font-medium">{t("items.references.title")}</h2>
          <ul className="grid gap-0.5 text-sm">
            {result.references.map((ref) => (
              <li key={ref.id}>
                {t(`items.references.types.${ref.reference_type}`)}
                {ref.company_name ? ` · ${ref.company_name}` : ""} ·{" "}
                <span className="font-mono">{ref.reference}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="grid gap-1">
        <h2 className="text-sm font-medium">{t("items.equivalences.title")}</h2>
        {result.equivalents.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("items.equivalences.empty")}</p>
        ) : (
          <ul className="grid gap-1 text-sm">
            {result.equivalents.map((row) => (
              <li key={row.item.id} className="flex flex-wrap items-center gap-2">
                <Link
                  to="/items/$itemId"
                  params={{ itemId: row.item.id }}
                  className="hover:underline"
                >
                  <span className="font-mono">{row.item.code}</span> · {row.item.name}
                </Link>
                <span>{t(`items.equivalences.kinds.${row.interchangeability}`)}</span>
                <span className="text-muted-foreground">
                  {row.two_way
                    ? t("items.equivalences.bothWays")
                    : t("items.equivalences.replacesThis")}
                </span>
                {row.conditions && (
                  <span className="text-muted-foreground">· {row.conditions}</span>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </article>
  );
}
