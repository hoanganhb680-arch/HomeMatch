import type {StyleSpecification, SymbolLayerSpecification} from "maplibre-gl";

// Leaflet's 256px zoom levels are one higher than MapLibre's 512px levels.
// Keep the source's low-zoom cartography. At walking scale, prioritize street
// names and address labels over POIs. Never manufacture an absent address.
export function walkingStyle(style: StyleSpecification): StyleSpecification {
  const labels = style.layers.find((l): l is SymbolLayerSpecification => l.type === "symbol"
    && l["source-layer"] === "transportation_name" && l.layout?.["symbol-placement"] === "line");
  if (!labels || !labels.source || style.sources[labels.source]?.type !== "vector") return style;
  const layers = style.layers.map(layer => {
    if (!("source-layer" in layer) || layer.source !== labels.source) return layer;
    if (layer.type === "symbol" && layer["source-layer"] === "transportation_name"
      && layer.layout?.["symbol-placement"] === "line" && layer.layout["text-field"]) {
      const updated: SymbolLayerSpecification = {
        ...layer, layout: {...layer.layout,
          "text-field": ["coalesce", ["get", "name"], ["get", "name_en"], ["get", "ref"], ""],
          "text-size": ["interpolate", ["linear"], ["zoom"], 13, 12, 16, 13, 19, 15],
          "text-padding": 2, "text-max-angle": 42,
        }, paint: {...layer.paint, "text-color": "#433451", "text-halo-color": "#fffefa", "text-halo-width": 1.6}
      };
      return updated;
    }
    if (layer["source-layer"] === "building" && layer.type === "fill") {
      const {maxzoom: _, ...footprints} = layer;
      return {...footprints, paint: {...layer.paint,
        "fill-color": "#e3dce1", "fill-outline-color": "#b8aebb"}};
    }
    return layer;
  });
  // Top-down outlines leave narrow passages visible, including on small screens.
  const hasFootprints = layers.some(l => l.type === "fill" && l["source-layer"] === "building" && l.source === labels.source);
  const result = layers.filter(l => !(hasFootprints && l.type === "fill-extrusion"
    && l["source-layer"] === "building" && l.source === labels.source));
  if (!result.some(l => l.type === "symbol" && l["source-layer"] === "housenumber")) {
    const addresses: SymbolLayerSpecification = {
      id: "address-number", type: "symbol", source: labels.source, "source-layer": "housenumber",
      minzoom: 17, filter: ["has", "housenumber"],
      layout: {
        "text-field": ["to-string", ["get", "housenumber"]],
        "text-font": labels.layout?.["text-font"] ?? ["Noto Sans Regular"],
        "text-size": ["interpolate", ["linear"], ["zoom"], 17, 10, 19, 13],
        "text-padding": 3, "text-max-width": 12,
      },
      paint: {"text-color": "#524064", "text-halo-color": "#fffdfb", "text-halo-width": 1.3},
    };
    result.splice(result.findIndex(l => l.id === labels.id), 0, addresses);
  }
  return {...style, layers: result};
}
