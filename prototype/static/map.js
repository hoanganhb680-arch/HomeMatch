import { cost, short, esc } from "./room.js";

let map,
  markers = new Map();
let geo;
function getOverview() {
  return (geo ??= fetch("/overview", { signal: AbortSignal.timeout(10000) })
    .then(async (res) => {
      if (!res.ok) throw new Error();
      const data = await res.json();
      if (
        !Array.isArray(data?.features) ||
        !Array.isArray(data.bbox) ||
        data.bbox.length !== 4 ||
        !data.bbox.every(Number.isFinite)
      )
        throw new Error();
      return data;
    })
    .catch(() => {
      geo = undefined;
      return null;
    }));
}
export function detach() {
  markers.clear();
  map?.remove();
  map = null;
}
export function highlight(id) {
  for (const [key, marker] of markers) {
    marker.getElement()?.classList.toggle("lit", key === id);
    marker.setZIndexOffset(key === id ? 1000 : 0);
  }
}
export async function showMap(box, rooms, basis, view, saveView) {
  const data = await getOverview();
  if (!box.isConnected) return;
  try {
    if (!window.L || !data) throw new Error();
    renderMap(box, rooms, basis, view, saveView, data);
  } catch {
    detach();
    geo = undefined;
    box.replaceChildren();
    box.textContent = "Không mở được bản đồ. Bạn vẫn xem được danh sách.";
    if (window.L) {
      const retry = document.createElement("button");
      retry.textContent = "Thử lại bản đồ";
      retry.onclick = () => {
        box.replaceChildren();
        showMap(box, rooms, basis, view, saveView);
      };
      box.append(retry);
    }
  }
}
function renderMap(box, rooms, basis, view, saveView, data) {
  const L = window.L;
  const pins = rooms.filter((r) => r.point);
  const [w, s, e, n] = data.bbox;
  map = L.map(box, {
    zoomControl: false,
    minZoom: 11,
    maxZoom: 17,
    preferCanvas: true,
  });
  L.control.zoom({ position: "topright" }).addTo(map);
  map.attributionControl.setPrefix(false);
  L.geoJSON(data, {
    attribution:
      '<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap</a>',
    interactive: false,
    style: ({ properties: { layer } }) => {
      if (["water", "park"].includes(layer))
        return {
          stroke: false,
          fillColor: layer === "water" ? "#abd8f3" : "#c2dcbd",
          fillOpacity: 1,
        };
      return {
        color:
          layer === "river"
            ? "#aad9ef"
            : ["primary", "trunk", "motorway"].includes(layer)
              ? "#f8ce8c"
              : "#fff",
        weight: layer === "tertiary" ? 2 : 4,
      };
    },
    pointToLayer: (f, ll) =>
      L.marker(ll, {
        interactive: false,
        keyboard: false,
        icon: L.divIcon({
          className: "place",
          html: esc(f.properties.name),
          iconSize: [110, 20],
        }),
      }),
  }).addTo(map);
  if (view) map.setView(view.center, view.zoom);
  else if (pins.length)
    map.fitBounds(
      pins.map((r) => r.point),
      { padding: [50, 55], maxZoom: 14 },
    );
  else
    map.fitBounds([
      [s, w],
      [n, e],
    ]);
  const onMove = () =>
    saveView({ center: map.getCenter(), zoom: map.getZoom() });
  map.on("moveend", onMove);
  for (const room of pins) {
    const { missing, total } = cost(room);
    const text =
      basis === "rent"
        ? short(room.rent)
        : (missing.length ? "≥ " : "") + short(total);
    const marker = L.marker(room.point, {
      title: room.title,
      alt: room.title,
      icon: L.divIcon({
        className: "pricePin",
        html: esc(text),
        iconSize: [90, 36],
      }),
    }).addTo(map);
    marker.on("click", () =>
      document.querySelector('[data-room="' + room.id + '"]')?.click(),
    );
    marker.on("mouseover", () =>
      document
        .querySelector('[data-card="' + room.id + '"]')
        ?.classList.add("lit"),
    );
    marker.on("mouseout", () =>
      document
        .querySelector('[data-card="' + room.id + '"]')
        ?.classList.remove("lit"),
    );
    markers.set(room.id, marker);
  }
  if (!pins.length) {
    const msg = document.createElement("p");
    msg.className = "mapNote";
    msg.textContent = "Chưa có vị trí đủ rõ để đặt ghim.";
    box.append(msg);
  }
  requestAnimationFrame(() => map?.invalidateSize());
}
