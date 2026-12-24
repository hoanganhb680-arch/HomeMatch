import * as L from "leaflet";
import type { Feature, Geometry } from "geojson";
import basemap from "./hanoi-overview.json";
import {walkingStyle} from "./street-style";

const [west, south, east, north] = basemap.bbox;
export const localCoverage = L.latLngBounds([south, west], [north, east]);
const styleUrl = "https://tiles.openfreemap.org/styles/liberty";
const mapStyle: Record<string, L.PathOptions> = {
  water: {stroke: false, fillOpacity: 1, fillColor: "#b0d6e8", className: "hanoi-water"},
  park: {stroke: false, fillOpacity: 1, fillColor: "#cfdfbd", className: "hanoi-park"},
  river: {color: "#a9cfe2", weight: 3, className: "hanoi-river"},
  tertiary: {color: "#fffefa", weight: 1.4, className: "hanoi-road-tertiary"},
  secondary: {color: "#fffefa", weight: 2.2, className: "hanoi-road-secondary"},
  primary: {color: "#e1b774", weight: 2.7, className: "hanoi-road-primary"},
  trunk: {color: "#d7a670", weight: 3.1, className: "hanoi-road-trunk"},
  motorway: {color: "#ca9a73", weight: 3.4, className: "hanoi-road-motorway"},
};

export function addOverview(instance: L.Map) {
  const labels = instance.createPane("hanoi-labels");
  labels.style.zIndex = "500";
  labels.style.pointerEvents = "none";
  return L.geoJSON(basemap.features as Feature<Geometry, {layer: string; name?: string}>[], {
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    interactive: false,
    style: feature => feature ? mapStyle[feature.properties.layer] : {},
    pointToLayer: (feature, point) => {
      const text = document.createElement("span");
      text.textContent = feature.properties.name ?? "";
      return L.marker(point, {
        pane: "hanoi-labels", keyboard: false, interactive: false,
        icon: L.divIcon({ html: text, className: "hanoi-location-label", iconSize: [0, 0] }),
      });
    },
  }).addTo(instance);
}

export type LayerStatus = "overview" | "loading" | "detail" | "offline";

export function streetLayer(map: L.Map, overview: L.Layer, notify: (state: LayerStatus) => void) {
  let generation = 0;
  let layer: L.Layer | undefined;
  let timer: number | undefined;
  let loading: AbortController | undefined;

  function clear() {
    generation++;
    loading?.abort();
    loading = undefined;
    window.clearTimeout(timer);
    layer?.remove();
    layer = undefined;
  }
  function hide() {
    clear();
    overview.addTo(map);
    notify("overview");
  }
  async function show() {
    clear();
    const attempt = generation;
    notify("loading");
    const ready = () => {
      if (generation !== attempt) return;
      window.clearTimeout(timer);
      overview.remove();
      notify("detail");
    };
    let fallback = false;
    function raster() {
      if (generation !== attempt || fallback) return;
      fallback = true;
      loading?.abort();
      window.clearTimeout(timer);
      layer?.remove();
      const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxNativeZoom: 19, maxZoom: 20,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
      });
      layer = tiles;
      tiles.once("tileload", ready).addTo(map);
      timer = window.setTimeout(() => {
        if (generation !== attempt) return;
        hide();
        notify("offline");
      }, 10000);
    }
    timer = window.setTimeout(raster, 12000);
    try {
      const {maplibreGL} = await import("@maplibre/maplibre-gl-leaflet");
      if (attempt !== generation || fallback) return;
      // Check support before adding a Leaflet layer whose constructor needs a WebGL context.
      const canvas = document.createElement("canvas");
      const gl = canvas.getContext("webgl2", {failIfMajorPerformanceCaveat: true});
      if (!gl) { raster(); return; }
      gl.getExtension("WEBGL_lose_context")?.loseContext();
      loading = new AbortController();
      const response = await fetch(styleUrl, {signal: loading.signal});
      if (!response.ok) throw new Error("Map style unavailable");
      const style = walkingStyle(await response.json());
      if (attempt !== generation || fallback) return;
      const vector = maplibreGL({style,
        attributionControl: false, canvasContextAttributes: {antialias: false}});
      vector.addTo(map);
      layer = vector;
      const credit = '<a href="https://openfreemap.org/">OpenFreeMap</a> · <a href="https://openmaptiles.org/">OpenMapTiles</a> · © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
      map.attributionControl.addAttribution(credit);
      vector.once("remove", () => map.attributionControl.removeAttribution(credit));
      const rendering = vector.getMaplibreMap();
      rendering.once("idle", () => {
        if (layer !== vector || generation !== attempt) return;
        if (rendering.queryRenderedFeatures().length) ready();
        else raster();
      });
    } catch { raster(); }
  }
  return {show, hide, dispose: clear};
}
