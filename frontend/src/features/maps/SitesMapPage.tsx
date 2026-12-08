import { Link } from "@tanstack/react-router";
import "leaflet/dist/leaflet.css";
import { useTranslation } from "react-i18next";
import { CircleMarker, MapContainer, Popup, TileLayer, Tooltip } from "react-leaflet";
import { useSitesMap, type SiteOnMap } from "./api";

const TILES =
  (import.meta.env.VITE_TILE_URL as string | undefined) ??
  "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
const TUNISIA: [number, number] = [34.2, 9.6];

function percent(value: number | null | undefined, language: string): string {
  return value == null
    ? "—"
    : `${new Intl.NumberFormat(language, { maximumFractionDigits: 1 }).format(value * 100)} %`;
}

/** Résumé d'un site (popup et liste) : machines en panne, OT ouverts, disponibilité 30 j. */
function SiteSummary({ site }: { site: SiteOnMap }) {
  const { t, i18n } = useTranslation();
  return (
    <div className="grid gap-0.5 text-sm">
      <strong>
        {site.code} — {site.name}
      </strong>
      <span>{t("sitesMap.down", { count: site.machines_down, total: site.machines })}</span>
      <span>{t("sitesMap.open", { count: site.open_work_orders })}</span>
      <span>
        {t("sitesMap.availability", { value: percent(site.availability, i18n.language) })}
      </span>
    </div>
  );
}

/** Carte des sites (lot 25.3, SPEC 4.2) : sites géolocalisés sur OpenStreetMap ; au clic, résumé. */
export function SitesMapPage() {
  const { t } = useTranslation();
  const { data: sites = [], isPending } = useSitesMap();
  const placed = sites.filter((site) => site.latitude != null && site.longitude != null);
  const center: [number, number] = placed.length
    ? [
        placed.reduce((sum, site) => sum + Number(site.latitude), 0) / placed.length,
        placed.reduce((sum, site) => sum + Number(site.longitude), 0) / placed.length,
      ]
    : TUNISIA;
  return (
    <div className="grid gap-4">
      <div className="grid gap-1">
        <h1 className="text-2xl font-semibold">{t("sitesMap.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("sitesMap.help")}</p>
      </div>
      {isPending ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="h-[60vh] min-h-[380px] overflow-hidden rounded-lg border">
            <MapContainer center={center} zoom={7} className="h-full w-full" scrollWheelZoom>
              <TileLayer url={TILES} attribution={ATTRIBUTION} />
              {placed.map((site) => (
                <CircleMarker
                  key={site.id}
                  center={[Number(site.latitude), Number(site.longitude)]}
                  radius={10 + Math.min(site.open_work_orders, 20) / 2}
                  pathOptions={{
                    color: site.machines_down > 0 ? "#b91c1c" : "#15803d",
                    fillColor: site.machines_down > 0 ? "#ef4444" : "#22c55e",
                    fillOpacity: 0.7,
                  }}
                >
                  <Tooltip>{site.code}</Tooltip>
                  <Popup>
                    <SiteSummary site={site} />
                  </Popup>
                </CircleMarker>
              ))}
            </MapContainer>
          </div>
          <ul className="grid content-start gap-2" aria-label={t("sitesMap.list")}>
            {sites.map((site) => (
              <li key={site.id} className="rounded-md border p-3" aria-label={site.code}>
                <SiteSummary site={site} />
                {site.latitude == null && (
                  <span className="text-xs text-amber-700">{t("sitesMap.noCoordinates")}</span>
                )}
                <Link
                  to="/indicators"
                  search={{ site: site.id }}
                  className="mt-1 block text-xs underline-offset-2 hover:underline"
                >
                  {t("sitesMap.indicators")}
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
