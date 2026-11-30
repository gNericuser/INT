import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import type { EventCollection, EventFeature } from "../types";
import { TYPE_COLORS } from "../types";

const EMPTY: EventCollection = { type: "FeatureCollection", features: [] };

function osmRasterStyle(): maplibregl.StyleSpecification {
  return {
    version: 8,
    glyphs: "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
    sources: {
      osm: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        attribution: "&copy; OpenStreetMap contributors",
      },
    },
    layers: [{ id: "osm", type: "raster", source: "osm", minzoom: 0, maxzoom: 19 }],
  };
}

// maplibre-gl v4 style-spec types are strict; expressions are plain arrays at runtime.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Expr = any;

function typeColorExpression(): Expr {
  const pairs: (string | number)[] = [];
  for (const [t, c] of Object.entries(TYPE_COLORS)) pairs.push(t, c);
  return ["match", ["get", "type"], ...pairs, "#95a5a6"];
}

interface Props {
  features: EventFeature[];
  activeSources: Set<string>;
  selectedId: number | null;
  onBoundsChange: (bbox: string) => void;
  onSelect: (f: EventFeature) => void;
}

export default function MapView(props: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const handlersRef = useRef(props);
  handlersRef.current = props;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const customStyle = import.meta.env.VITE_MAP_STYLE_URL as string | undefined;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: customStyle || osmRasterStyle(),
      center: [10, 25],
      zoom: 2,
      maxZoom: 18,
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), "top-right");

    map.on("load", () => {
      map.addSource("events", {
        type: "geojson",
        data: EMPTY,
        cluster: true,
        clusterMaxZoom: 14,
        clusterRadius: 50,
      });
      map.addLayer({
        id: "clusters",
        type: "circle",
        source: "events",
        filter: ["has", "point_count"],
        paint: {
          "circle-color": ["step", ["get", "point_count"], "#51bbd6", 50, "#f1f075", 200, "#f28cb1"],
          "circle-radius": ["step", ["get", "point_count"], 15, 50, 20, 200, 25],
          "circle-stroke-width": 1,
          "circle-stroke-color": "#fff",
        },
      });
      map.addLayer({
        id: "cluster-count",
        type: "symbol",
        source: "events",
        filter: ["has", "point_count"],
        layout: {
          "text-field": ["get", "point_count_abbreviated"],
          "text-font": ["Open Sans Semibold", "Arial Unicode MS Bold"],
          "text-size": 12,
        },
      });
      map.addLayer({
        id: "unclustered",
        type: "circle",
        source: "events",
        filter: ["!", ["has", "point_count"]],
        paint: {
          "circle-color": typeColorExpression(),
          "circle-radius": 6,
          "circle-stroke-width": 1.5,
          "circle-stroke-color": "#fff",
        },
      });
      map.addLayer({
        id: "selected",
        type: "circle",
        source: "events",
        filter: ["==", ["get", "id"], -1],
        paint: {
          "circle-color": "rgba(0,0,0,0)",
          "circle-radius": 11,
          "circle-stroke-width": 3,
          "circle-stroke-color": "#ffffff",
        },
      });

      map.on("click", "clusters", async (e) => {
        const points = map.queryRenderedFeatures(e.point, { layers: ["clusters"] });
        if (!points.length) return;
        const clusterId = points[0].properties?.cluster_id;
        const source = map.getSource("events") as maplibregl.GeoJSONSource;
        const zoom = await source.getClusterExpansionZoom(clusterId);
        const geom = points[0].geometry as GeoJSON.Point;
        map.easeTo({ center: geom.coordinates as [number, number], zoom });
      });
      map.on("click", "unclustered", (e) => {
        const f = e.features?.[0] as unknown as EventFeature | undefined;
        if (f) handlersRef.current.onSelect(f);
      });
      map.on("mouseenter", "unclustered", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "unclustered", () => {
        map.getCanvas().style.cursor = "";
      });

      let timer: number | undefined;
      map.on("moveend", () => {
        window.clearTimeout(timer);
        timer = window.setTimeout(() => {
          const b = map.getBounds();
          handlersRef.current.onBoundsChange(`${b.getWest()},${b.getSouth()},${b.getEast()},${b.getNorth()}`);
        }, 400);
      });
      // initial bounds
      const b = map.getBounds();
      handlersRef.current.onBoundsChange(`${b.getWest()},${b.getSouth()},${b.getEast()},${b.getNorth()}`);
    });

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getSource("events")) return;
    const fc: EventCollection = { type: "FeatureCollection", features: props.features };
    (map.getSource("events") as maplibregl.GeoJSONSource).setData(fc);
  }, [props.features]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getLayer("unclustered")) return;
    const sources = [...props.activeSources];
    const srcExpr: Expr = sources.length ? ["in", ["get", "source"], ["literal", sources]] : ["literal", false];
    map.setFilter("unclustered", ["all", ["!", ["has", "point_count"]], srcExpr] as Expr);
    map.setFilter("clusters", ["all", ["has", "point_count"], srcExpr] as Expr);
  }, [props.activeSources]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getLayer("selected")) return;
    map.setFilter("selected", ["==", ["get", "id"], props.selectedId ?? -1] as Expr);
  }, [props.selectedId]);

  return <div ref={containerRef} className="map-container" />;
}
