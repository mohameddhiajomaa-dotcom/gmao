import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect } from "react";
import {
  CircleMarker,
  ImageOverlay,
  MapContainer,
  Marker,
  Polygon,
  Polyline,
  Tooltip,
  useMap,
  useMapEvents,
} from "react-leaflet";
import "./floor-plans.css";
import {
  footprint,
  fromLatLng,
  STATUS_COLORS,
  toLatLng,
  ZONE_COLORS,
  type Point,
} from "./geometry";

export type MapMachine = {
  id: string;
  code: string;
  name: string;
  status: string;
  criticality?: string;
  family?: string | null;
  x: number;
  y: number;
  rotation: number;
  width: number | null;
  depth: number | null;
  openOrders: number;
  overdueOrders: number;
};
export type MapZone = {
  id: string;
  name: string;
  type: string;
  color: string;
  polygon: Point[];
  /** Carte de chaleur (lot 25.3) : intensité de 0 à 1 et libellé de la valeur. */
  heat?: number;
  heatLabel?: string;
};
export type MapPoint = {
  id: string;
  code: string;
  label: string;
  type: string;
  x: number;
  y: number;
};
export type MapWarehouse = { id: string; code: string; name: string; x: number; y: number };

export type PlanMapProps = {
  imageUrl: string | null;
  size: { width: number; height: number };
  machines: MapMachine[];
  zones: MapZone[];
  points: MapPoint[];
  warehouses: MapWarehouse[];
  selectedId?: string | null;
  focusId?: string | null;
  /** Points en cours (zone dessinée, calibrage). */
  draft?: Point[];
  draftClosed?: boolean;
  draggable?: boolean;
  onMapClick?: (point: Point) => void;
  onMachineClick?: (id: string) => void;
  onMachineDrag?: (id: string, point: Point) => void;
  onPointClick?: (id: string) => void;
  onZoneClick?: (id: string) => void;
  onWarehouseClick?: (id: string) => void;
};

const POINT_SYMBOLS: Record<string, string> = {
  ELECTRICAL_ISOLATOR: "Q",
  VALVE: "V",
  ELECTRICAL_CABINET: "A",
  FIRE_EXTINGUISHER: "E",
  EMERGENCY_SHOWER: "D",
  FIRST_AID: "+",
  ASSEMBLY_POINT: "R",
  OTHER: "•",
};

function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (char) => `&#${char.charCodeAt(0)};`);
}

function machineIcon(machine: MapMachine, selected: boolean): L.DivIcon {
  const color = STATUS_COLORS[machine.status] ?? STATUS_COLORS.STOPPED;
  const classes = ["plan-machine"];
  if (machine.overdueOrders > 0) classes.push("plan-machine--late");
  if (selected) classes.push("plan-machine--selected");
  const badge =
    machine.openOrders > 0 ? `<b class="plan-machine__badge">${machine.openOrders}</b>` : "";
  return L.divIcon({
    className: "plan-icon",
    html: `<span class="${classes.join(" ")}" style="--plan-color:${color}">${badge}</span>`,
    iconSize: [22, 22],
    iconAnchor: [11, 11],
  });
}

function pointIcon(point: MapPoint): L.DivIcon {
  return L.divIcon({
    className: "plan-icon",
    html: `<span class="plan-point plan-point--${point.type.toLowerCase()}">${escapeHtml(
      POINT_SYMBOLS[point.type] ?? "•",
    )}</span>`,
    iconSize: [18, 18],
    iconAnchor: [9, 9],
  });
}

const WAREHOUSE_ICON = L.divIcon({
  className: "plan-icon",
  html: '<span class="plan-warehouse">M</span>',
  iconSize: [22, 22],
  iconAnchor: [11, 11],
});

/** Cadre le plan entier à l'ouverture ou quand l'image change de taille. */
function FitImage({ size }: { size: { width: number; height: number } }) {
  const map = useMap();
  useEffect(() => {
    if (size.width > 0 && size.height > 0) {
      map.fitBounds(
        [
          [0, 0],
          [size.height, size.width],
        ],
        { padding: [8, 8] },
      );
    }
  }, [map, size.width, size.height]);
  return null;
}

/** « Où est la machine X ? » : centre le plan sur la machine, un peu plus près que le plan entier.
 *  Dépend des coordonnées (pas de l'objet) : le rafraîchissement en direct ne recentre pas. */
function Focus({
  id,
  x,
  y,
  size,
}: {
  id: string | null;
  x: number | null;
  y: number | null;
  size: { width: number; height: number };
}) {
  const map = useMap();
  useEffect(() => {
    if (id === null || x === null || y === null) return;
    const fit = map.getBoundsZoom([
      [0, 0],
      [size.height, size.width],
    ]);
    map.setView(toLatLng({ x, y }, size.height), Math.max(map.getZoom(), fit + 1));
  }, [map, id, x, y, size.width, size.height]);
  return null;
}

function Clicks({ height, onClick }: { height: number; onClick?: (point: Point) => void }) {
  useMapEvents({
    click(event) {
      onClick?.(fromLatLng(event.latlng.lat, event.latlng.lng, height));
    },
  });
  return null;
}

/** Plan d'usine Leaflet (`CRS.Simple`) : image, zones, machines, points, magasins. */
export function PlanMap(props: PlanMapProps) {
  const { size, machines, zones, points, warehouses, selectedId, focusId, draft = [] } = props;
  const height = size.height;
  const bounds: L.LatLngBoundsExpression = [
    [0, 0],
    [size.height, size.width],
  ];
  const focused = machines.find((row) => row.id === focusId) ?? null;

  return (
    <MapContainer
      crs={L.CRS.Simple}
      bounds={bounds}
      minZoom={-6}
      maxZoom={6}
      zoomSnap={0.25}
      attributionControl={false}
      className="plan-map"
    >
      <FitImage size={size} />
      <Focus id={focused?.id ?? null} x={focused?.x ?? null} y={focused?.y ?? null} size={size} />
      <Clicks height={height} onClick={props.onMapClick} />
      {props.imageUrl && <ImageOverlay url={props.imageUrl} bounds={bounds} />}
      {zones.map((zone) => (
        <Polygon
          key={zone.id}
          positions={zone.polygon.map((point) => toLatLng(point, height))}
          pathOptions={
            zone.heat !== undefined
              ? {
                  color: "#b91c1c",
                  fillColor: "#dc2626",
                  weight: 1,
                  fillOpacity: 0.06 + 0.6 * zone.heat,
                  className: "plan-heat",
                }
              : {
                  color: zone.color || ZONE_COLORS[zone.type] || ZONE_COLORS.OTHER,
                  weight: zone.type === "DANGER" || zone.type === "ATEX" ? 2 : 1.5,
                  dashArray: zone.type === "DANGER" || zone.type === "ATEX" ? "6 4" : undefined,
                  fillOpacity: zone.type === "DANGER" || zone.type === "ATEX" ? 0.12 : 0.05,
                }
          }
          eventHandlers={{ click: () => props.onZoneClick?.(zone.id) }}
        >
          <Tooltip sticky>
            {zone.name}
            {zone.heatLabel ? ` · ${zone.heatLabel}` : ""}
          </Tooltip>
        </Polygon>
      ))}
      {machines.map((machine) =>
        machine.width && machine.depth ? (
          <Polygon
            key={`fp-${machine.id}`}
            positions={footprint(
              { x: machine.x, y: machine.y },
              machine.width,
              machine.depth,
              machine.rotation,
            ).map((point) => toLatLng(point, height))}
            pathOptions={{
              color: STATUS_COLORS[machine.status] ?? STATUS_COLORS.STOPPED,
              weight: 1,
              fillOpacity: 0.15,
            }}
            interactive={false}
          />
        ) : null,
      )}
      {warehouses.map((warehouse) => (
        <Marker
          key={warehouse.id}
          position={toLatLng(warehouse, height)}
          icon={WAREHOUSE_ICON}
          eventHandlers={{ click: () => props.onWarehouseClick?.(warehouse.id) }}
        >
          <Tooltip>{`${warehouse.code} · ${warehouse.name}`}</Tooltip>
        </Marker>
      ))}
      {points.map((point) => (
        <Marker
          key={point.id}
          position={toLatLng(point, height)}
          icon={pointIcon(point)}
          eventHandlers={{ click: () => props.onPointClick?.(point.id) }}
        >
          <Tooltip>{`${point.code} · ${point.label}`}</Tooltip>
        </Marker>
      ))}
      {machines.map((machine) => (
        <Marker
          key={machine.id}
          position={toLatLng(machine, height)}
          icon={machineIcon(machine, machine.id === selectedId || machine.id === focusId)}
          draggable={Boolean(props.draggable)}
          zIndexOffset={machine.id === selectedId ? 1000 : 0}
          eventHandlers={{
            click: () => props.onMachineClick?.(machine.id),
            dragend: (event) => {
              const latlng = (event.target as L.Marker).getLatLng();
              props.onMachineDrag?.(machine.id, fromLatLng(latlng.lat, latlng.lng, height));
            },
          }}
        >
          <Tooltip direction="top" offset={[0, -10]}>
            {`${machine.code} · ${machine.name}`}
          </Tooltip>
        </Marker>
      ))}
      {draft.length > 0 &&
        (props.draftClosed && draft.length > 2 ? (
          <Polygon
            positions={draft.map((point) => toLatLng(point, height))}
            pathOptions={{ color: "#2563eb", dashArray: "4 4" }}
          />
        ) : (
          <Polyline
            positions={draft.map((point) => toLatLng(point, height))}
            pathOptions={{ color: "#2563eb", dashArray: "4 4" }}
          />
        ))}
      {draft.map((point, index) => (
        <CircleMarker
          key={`draft-${index}`}
          center={toLatLng(point, height)}
          radius={5}
          pathOptions={{ color: "#2563eb", fillOpacity: 1 }}
        />
      ))}
    </MapContainer>
  );
}
