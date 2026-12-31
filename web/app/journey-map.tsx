"use client";

import * as L from "leaflet";
import {useEffect, useRef, useState} from "react";
import {addOverview, streetLayer, type LayerStatus} from "./map-base";
import type {MapIsochrone, MapJourney, MapPlace, MapPoint} from "./contracts";

export type PinRole = "origin" | "destination";
const coords = (p: MapPoint): L.LatLngTuple => [p.lat, p.lon];
const labels = {origin: "Điểm đi", destination: "Điểm đến"};

type ListingPin = {url: string; rank: number; title: string; point: MapPoint; price?: string};

type IsochroneOverlayProps = {
  isochrone?: MapIsochrone | null;
  isochroneMinutes?: number | null;
  isochroneBusy?: boolean;
  isochroneError?: string;
  onSelectIsochrone?: (minutes: number | null) => void;
};

type MapProps = IsochroneOverlayProps & {
  pins: ListingPin[]; selectedUrl: string; onSelect: (url: string) => void;
} & ({
  overview: true; origin?: never; destination?: never; journey?: never; picking?: never; onPick?: never;
} | {
  overview?: false; origin: MapPlace | null; destination: MapPlace | null; journey?: MapJourney;
  picking: PinRole | null; onPick: (p: MapPoint) => void;
});

function fitPins(map: L.Map, pins: ListingPin[], overview: boolean) {
  if (!pins.length) return;
  map.fitBounds(L.latLngBounds(pins.map(pin => coords(pin.point))),
    {animate: false, maxZoom: overview ? 16 : 18, padding: overview ? [68, 54] : [32, 32]});
}

export default function JourneyMap({
  origin, destination, journey, picking, onPick, pins, selectedUrl, onSelect, overview,
  isochrone, isochroneMinutes, isochroneBusy, isochroneError, onSelectIsochrone,
}: MapProps) {
  const initial = useRef({pins, overview});
  const element = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const detail = useRef<ReturnType<typeof streetLayer> | null>(null);
  const [expanded, setExpanded] = useState(false);
  const focusPoint = overview ? pins.find(pin => pin.url === selectedUrl)?.point : origin;
  const pinSignature = pins.map(p => `${p.url}@${p.point.lat.toFixed(4)},${p.point.lon.toFixed(4)}`).join("|");
  const lastSignature = useRef(pinSignature);
  const [status, setStatus] = useState<LayerStatus>("loading");
  useEffect(() => {
    if (!element.current) return;
    const m = L.map(element.current, {maxZoom: 20, minZoom: 2, scrollWheelZoom: false,
      zoomControl: false, zoomAnimation: false}).setView([0, 0], 2);
    m.attributionControl.setPrefix(false);
    L.control.zoom({zoomInTitle: "Phóng to", zoomOutTitle: "Thu nhỏ"}).addTo(m);
    // Stack the scale above attribution in the same Leaflet corner, even on very narrow maps.
    L.control.scale({imperial: false, position: "bottomright"}).addTo(m);
    const compactPins = () => {
      m.getContainer().classList.toggle("map-closeup", m.getZoom() >= m.getMaxZoom() - 1);
    };
    m.on("zoomend", compactPins);
    if (initial.current.overview) fitPins(m, initial.current.pins, true);
    const base = streetLayer(m, addOverview(m), setStatus);
    map.current = m;
    detail.current = base;
    void base.show();
    const observer = new ResizeObserver(() => m.invalidateSize({pan: true, animate: false}));
    observer.observe(element.current);
    return () => {observer.disconnect(); base.dispose(); m.remove(); map.current = null;};
  }, []);
  useEffect(() => {
    const m = map.current;
    if (!m || overview) return;
    const group = L.featureGroup().addTo(m);
    if (journey) {
      L.polyline(journey.path, {color: "#fff", weight: 8, opacity: 0.9, interactive: false}).addTo(group);
      L.polyline(journey.path, {color: "#71349b", weight: 5, className: "journey-route", interactive: false}).addTo(group);
    }
    for (const role of ["origin", "destination"] as const) {
      const place = role === "origin" ? origin : destination;
      if (!place) continue;
      const marker = L.circleMarker(coords(place), {radius: 8, color: "#fff", weight: 3,
        fillColor: role === "origin" ? "#7539a3" : "#09776b", fillOpacity: 1}).addTo(group);
      const label = document.createElement("span");
      label.textContent = labels[role];
      marker.bindTooltip(label, {permanent: true, direction: role === "origin" ? "left" : "right"});
    }
    if (origin && destination) m.fitBounds(group.getBounds(), {padding: [36, 30], maxZoom: 18, animate: false});
    else if (origin || destination) m.setView(coords((origin ?? destination)!), 17, {animate: false});
    return () => {group.remove();};
  }, [origin, destination, journey, overview]);

  useEffect(() => {
    const m = map.current;
    if (!m || !overview || !pins.length || pinSignature === lastSignature.current) return;
    lastSignature.current = pinSignature;
    fitPins(m, pins, true);
  }, [overview, pins, pinSignature]);

  useEffect(() => {
    const m = map.current;
    if (m && overview && focusPoint) m.panInside(coords(focusPoint), {padding: [68, 64], animate: false});
  }, [focusPoint, overview]);
  useEffect(() => {
    const m = map.current;
    if (!m) return;
    const layer = L.layerGroup().addTo(m);
    const groups = new Map<string, ListingPin[]>();
    for (const pin of pins) {
      const key = [pin.point.lat, pin.point.lon].join(",");
      groups.set(key, [...(groups.get(key) ?? []), pin]);
    }
    for (const group of groups.values()) {
      const active = group.some(pin => pin.url === selectedUrl);
      if (!overview && group.length === 1 && active) continue;
      const badge = document.createElement("span");
      badge.textContent = group.map(pin => pin.rank).join(" · ");
      if (overview && group.length === 1 && group[0].price) {
        const rank = document.createElement("b");
        rank.textContent = String(group[0].rank);
        const amount = document.createElement("span");
        amount.className = "pin-amount";
        amount.textContent = group[0].price + " ₫";
        badge.replaceChildren(rank, amount);
      }
      const title = group.map(pin => [`Tin ${pin.rank}`, pin.title, pin.price && pin.price + " ₫"].filter(Boolean).join(" · ")).join(" / ");
      const size: L.PointTuple = overview ? [120, 36] : [40, 26];
      const marker = L.marker(coords(group[0].point), {title, alt: title, keyboard: true, zIndexOffset: active ? 800 : 0,
        icon: L.divIcon({className: "journey-listing-pin" + (overview && active ? " selected-pin" : ""),
          html: badge, iconSize: size, iconAnchor: [size[0] / 2, overview ? size[1] + 4 : size[1] / 2]})}).addTo(layer);
      if (group.length === 1) marker.on("click", () => onSelect(group[0].url));
      else {
        const list = document.createElement("div");
        for (const item of group) {
          const button = document.createElement("button");
          button.type = "button"; button.textContent = `Tin ${item.rank} · ${item.title}`;
          button.addEventListener("click", () => {marker.closePopup(); onSelect(item.url);});
          list.appendChild(button);
        }
        marker.bindPopup(list);
      }
    }
    return () => {layer.remove();};
  }, [pins, selectedUrl, onSelect, overview]);

  useEffect(() => {
    const m = map.current;
    if (!m || !isochrone?.features?.length) return;
    const sorted = [...isochrone.features].sort(
      (a, b) => Number(b.properties?.contour ?? 0) - Number(a.properties?.contour ?? 0),
    );
    const maxContour = Math.max(...sorted.map(f => Number(f.properties?.contour ?? 0)), 1);
    const layer = L.geoJSON(
      {type: "FeatureCollection", features: sorted} as unknown as GeoJSON.GeoJsonObject,
      {
        interactive: false,
        style: (feature) => {
          const contour = Number((feature?.properties as {contour?: number} | undefined)?.contour ?? maxContour);
          const isOuter = sorted.length > 1 && contour === maxContour;
          return {
            color: "#6442ce",
            weight: isOuter ? 1.8 : 2.2,
            dashArray: isOuter ? "6 4" : undefined,
            fillColor: "#6442ce",
            fillOpacity: isOuter ? 0.08 : 0.16,
          };
        },
      },
    ).addTo(m);
    const originPin = L.circleMarker(coords(isochrone.origin), {
      radius: 6,
      color: "#ffffff",
      weight: 2.5,
      fillColor: "#0b6e69",
      fillOpacity: 1,
      interactive: false,
    }).addTo(m);
    return () => {
      layer.remove();
      originPin.remove();
    };
  }, [isochrone]);

  useEffect(() => {
    const m = map.current;
    if (!m || !picking || !onPick) return;
    const handler = (e: L.LeafletMouseEvent) => onPick({lat: e.latlng.lat, lon: e.latlng.lng});
    m.on("click", handler);
    return () => {m.off("click", handler);};
  }, [picking, onPick]);

  return <div className="map-explorer" data-expanded={expanded}>
    <div className="research-map-frame journey-frame" data-basemap={status} data-picking={!!picking}>
      <div className="research-map-canvas" ref={element} role="group" aria-label={overview ? "Vị trí các tin thuê" : "Bản đồ đường đi"} />
      {onSelectIsochrone && (
        <div className="isochrone-toolbar" role="group" aria-label="Vùng thời gian di chuyển Valhalla">
          <span className="isochrone-label">Isochrone</span>
          {[10, 15, 20].map(mins => (
            <button
              key={mins}
              type="button"
              className={"isochrone-pill" + (isochroneMinutes === mins ? " active" : "")}
              aria-pressed={isochroneMinutes === mins}
              disabled={isochroneBusy}
              onClick={() => onSelectIsochrone(isochroneMinutes === mins ? null : mins)}
            >
              {mins}p
            </button>
          ))}
          {isochroneMinutes != null && (
            <button
              type="button"
              className="isochrone-pill isochrone-clear"
              onClick={() => onSelectIsochrone(null)}
              aria-label="Ẩn vùng thời gian di chuyển"
            >
              Tắt
            </button>
          )}
        </div>
      )}
      {isochroneBusy && <span className="map-layer-message" role="status">Đang dựng vùng di chuyển Valhalla…</span>}
      {!isochroneBusy && isochroneError && <span className="map-layer-message" role="status">{isochroneError}</span>}
      {!isochroneBusy && !isochroneError && status === "loading" && <span className="map-layer-message" role="status">Đang tải chi tiết đường phố…</span>}
      {!picking && pins.length > 0 && <button type="button" className="research-fit" onClick={() => {
        if (map.current) fitPins(map.current, pins, !!overview);
      }}>Xem {pins.length} tin có ghim</button>}
      {picking && <button type="button" className="research-fit" onClick={() => {
        const p = map.current?.getCenter(); if (p) onPick?.({lat: p.lat, lon: p.lng});
      }}>Đặt ghim ở giữa bản đồ</button>}
    </div>
    <div className="map-actions">
      {focusPoint && !picking && <button type="button" onClick={() => {
        const m = map.current;
        if (!m) return;
        m.setView(coords(focusPoint), Math.max(m.getZoom(), m.getMaxZoom() - 1), {animate: false});
        if (status === "offline") void detail.current?.show();
      }}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3"/>
        </svg>Xem quanh ghim
      </button>}
      <button type="button" aria-expanded={expanded} onClick={() => setExpanded(value => !value)}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <path d={expanded ? "M3 9h6V3m12 12h-6v6M9 9 3 3m12 12 6 6" : "M9 3H3v6m12 12h6v-6M3 3l6 6m12 12-6-6"}/>
        </svg>{expanded ? "Thu gọn" : "Mở rộng"}
      </button>
    </div>
    {status === "offline" && <p role="status">Chưa tải được lớp đường phố. Nền cục bộ chỉ phủ trung tâm Hà Nội. <button
      type="button" className="text-button" onClick={() => void detail.current?.show()}>Tải lại đường phố</button></p>}
  </div>;
}
