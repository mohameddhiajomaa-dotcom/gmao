import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { CustomWidget, CustomWidgetData } from "./api";

type Item = CustomWidgetData["items"][number];

function ItemLink({ item }: { item: Item }) {
  const text = (
    <>
      <span className="font-mono">{item.code}</span> · {item.label}
    </>
  );
  const className = "underline-offset-4 hover:underline";
  switch (item.link) {
    case "work_order":
      return (
        <Link
          to="/work-orders/$workOrderId"
          params={{ workOrderId: item.id }}
          className={className}
        >
          {text}
        </Link>
      );
    case "asset":
      return (
        <Link to="/assets/$assetId" params={{ assetId: item.id }} className={className}>
          {text}
        </Link>
      );
    case "item":
      return (
        <Link to="/items/$itemId" params={{ itemId: item.id }} className={className}>
          {text}
        </Link>
      );
    case "request":
      return (
        <Link to="/requests" className={className}>
          {text}
        </Link>
      );
    default:
      return (
        <Link to="/preventive/plans" className={className}>
          {text}
        </Link>
      );
  }
}

/** Contenu d'un widget sur mesure (bloc 4.1, E67) : nombre, barres, courbe ou liste. */
export function CustomWidgetBody({
  widget,
  data,
}: {
  widget: Pick<CustomWidget, "display" | "measure">;
  data: CustomWidgetData;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage ?? "fr";
  const number = new Intl.NumberFormat(language, { maximumFractionDigits: 1 });
  const total = (
    <p className="flex items-baseline gap-2">
      <span className="text-3xl font-semibold tabular-nums">{number.format(data.total)}</span>
      <span className="text-sm text-muted-foreground">
        {t(`customWidgets.measureUnit.${widget.measure ?? "COUNT"}`)}
      </span>
    </p>
  );
  if (widget.display === "COUNT") return total;
  if (widget.display === "BREAKDOWN") {
    const max = Math.max(1, ...data.values.map((row) => row.value));
    return (
      <div className="grid gap-2">
        {total}
        {data.values.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t("home.nothing")}</p>
        ) : (
          <ul className="grid gap-1.5 text-sm" aria-label={t("customWidgets.displays.BREAKDOWN")}>
            {data.values.map((row) => (
              <li
                key={row.key || "empty"}
                className="grid grid-cols-[8rem_1fr_auto] items-center gap-2"
              >
                <span className="truncate" title={row.label}>
                  {row.label}
                </span>
                <span className="h-2.5 rounded-full bg-muted">
                  <span
                    className="block h-2.5 rounded-full bg-[var(--chart-1)]"
                    style={{ width: `${(row.value / max) * 100}%` }}
                  />
                </span>
                <span className="tabular-nums">{number.format(row.value)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    );
  }
  if (widget.display === "TREND") {
    const points = data.series.map((point) => ({
      month: new Date(`${point.month}T00:00:00`).toLocaleDateString(language, {
        month: "short",
        year: "2-digit",
      }),
      value: point.value,
    }));
    const last = data.series.at(-1)?.value ?? 0;
    return (
      <div className="grid gap-2">
        <p className="text-sm text-muted-foreground">
          {t("customWidgets.lastMonth", { value: number.format(last) })}
        </p>
        <div className="h-40" role="img" aria-label={t("customWidgets.displays.TREND")}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={points} margin={{ top: 4, right: 8, bottom: 0, left: -16 }}>
              <CartesianGrid strokeDasharray="3 3" className="stroke-border" vertical={false} />
              <XAxis dataKey="month" fontSize={11} />
              <YAxis fontSize={11} allowDecimals={false} />
              <Tooltip />
              <Area
                type="monotone"
                dataKey="value"
                stroke="var(--chart-1)"
                fill="var(--chart-1)"
                fillOpacity={0.2}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    );
  }
  return (
    <div className="grid gap-2">
      {total}
      {data.items.length === 0 ? (
        <p className="text-sm text-muted-foreground">{t("home.nothing")}</p>
      ) : (
        <ul className="grid gap-1 text-sm">
          {data.items.map((item) => (
            <li key={`${item.link}-${item.id}-${item.code}`}>
              <ItemLink item={item} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
