"use client";

import * as L from "leaflet";
import { useEffect, useRef } from "react";
import type { Feature, Geometry } from "geojson";
import basemap from "./hanoi-overview.json";
import { candidateLabels, rentLabel, type Candidate } from "./research-preview-data";

const hanoi: L.LatLngBoundsExpression = [[21.008, 105.774], [21.055, 105.835]];
const [west, south, east, north] = basemap.bbox;
const coverage: L.LatLngBoundsExpression = [[south, west], [north, east]];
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
const pointStates = { checking: "•", match: "✓", verify: "?", excluded: "−" };
const fitOptions = { padding: L.point(24, 24), maxZoom: 14, animate: false };

export default function ResearchMap({ candidates, selectedId, onSelect, focusRequest }: {
  candidates: Candidate[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  focusRequest: { id: string } | null;
}) {
  const element = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const markers = useRef(new Map<string, { marker: L.Marker; circle?: L.Circle }>());
  const callback = useRef(onSelect);
  useEffect(() => { callback.current = onSelect; }, [onSelect]);

  useEffect(() => {
    if (!element.current) return;
    const instance = L.map(element.current, {
      maxZoom: 16, minZoom: 11, maxBounds: coverage, maxBoundsViscosity: 1,
      zoomControl: false, scrollWheelZoom: false, zoomSnap: 0.5,
      zoomAnimation: !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
      fadeAnimation: false,
    }).fitBounds(hanoi, fitOptions);
    map.current = instance;
    instance.attributionControl.setPrefix(false);
    L.control.zoom({ zoomInTitle: "Phóng to", zoomOutTitle: "Thu nhỏ" }).addTo(instance);
    const labels = instance.createPane("hanoi-labels");
    labels.style.zIndex = "500";
    labels.style.pointerEvents = "none";
    L.geoJSON(basemap.features as Feature<Geometry, {layer: string; name?: string}>[], {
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
    const observer = new ResizeObserver(() => instance.invalidateSize({ pan: false }));
    observer.observe(element.current);
    const cache = markers.current;
    return () => {
      observer.disconnect();
      instance.remove();
      cache.clear();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const instance = map.current;
    if (!instance) return;
    const visible = candidates.filter(item => item.position && item.status !== "excluded");
    const visibleIds = new Set(visible.map(item => item.id));
    for (const [id, layers] of markers.current) {
      if (!visibleIds.has(id)) {
        layers.marker.remove();
        layers.circle?.remove();
        markers.current.delete(id);
      }
    }
    for (const candidate of visible) {
      const position = candidate.position;
      if (!position) continue;
      const coords: L.LatLngTuple = [position.lat, position.lng];
      let layers = markers.current.get(candidate.id);
      if (!layers) {
        const label = document.createElement("span");
        const marker = L.marker(coords, {
          icon: L.divIcon({ html: label, className: "research-map-pin", iconSize: [120, 34], iconAnchor: [60, 36] }),
        }).addTo(instance);
        marker.on("click", () => callback.current(candidate.id));
        marker.getElement()?.addEventListener("keydown", event => {
          if (event.key !== " ") return;
          event.preventDefault();
          callback.current(candidate.id);
        });
        layers = { marker };
        markers.current.set(candidate.id, layers);
      }
      layers.marker.setLatLng(coords);
      if (position.accuracy === "area") {
        layers.circle ??= L.circle(coords, {
          radius: 300, color: "#96621d", fillOpacity: 0.12, dashArray: "5 5", weight: 2, interactive: false,
        }).addTo(instance);
        layers.circle.setLatLng(coords);
      } else if (layers.circle) {
        layers.circle.remove();
        layers.circle = undefined;
      }
      const selected = selectedId === candidate.id;
      const pin = layers.marker.getElement();
      pin?.setAttribute("aria-label", "Ghim " + candidate.title);
      pin?.setAttribute("aria-pressed", String(selected));
      pin?.setAttribute("title", candidate.title + " · " + candidateLabels[candidate.status]);
      pin?.setAttribute("data-status", candidate.status);
      if (pin?.firstElementChild) {
        const compactRent = (candidate.rent / 1_000_000).toLocaleString("vi-VN")
          + (candidate.rentBasis === "person" ? " tr/người" : " tr");
        pin.firstElementChild.textContent = pointStates[candidate.status] + "  " + compactRent;
        pin.firstElementChild.setAttribute("aria-hidden", "true");
      }
      layers.marker.setZIndexOffset(selected ? 900 : candidate.status === "match" ? 400 : 0);
    }
  }, [candidates, selectedId]);

  useEffect(() => {
    const marker = focusRequest && markers.current.get(focusRequest.id)?.marker;
    if (!marker) return;
    const animate = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    map.current?.panInside(marker.getLatLng(), { padding: L.point(44, 40), animate, duration: 0.22 });
  }, [focusRequest]);

  function fit() {
    const points = [...markers.current.values()].map(({ marker }) => marker.getLatLng());
    map.current?.fitBounds(points.length > 1 ? L.latLngBounds(points) : hanoi, fitOptions);
  }

  const selected = candidates.find(candidate => candidate.id === selectedId);
  return <div className="research-map-frame">
    <div ref={element} className="research-map-canvas" role="group" aria-label="Bản đồ Hà Nội" />
    <button type="button" className="research-fit" onClick={fit} title="Đưa các điểm về cùng một khung nhìn">Toàn cảnh</button>
    <span className="sr-only" aria-live="polite">
      {selected && selected.position ? `${selected.title}, ${rentLabel(selected)}` : ""}
    </span>
  </div>;
}
