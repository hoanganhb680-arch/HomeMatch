import {expect, test} from "@playwright/test";
import type {StyleSpecification} from "maplibre-gl";
import {walkingStyle} from "../app/street-style";

test("close-up map uses the streets' own source and keeps unrelated overlays", () => {
  const base: StyleSpecification = {
    version: 8, sources: {streets: {type: "vector"}, other: {type: "vector"}},
    layers: [
      {id: "footprints", type: "fill", source: "streets", "source-layer": "building", maxzoom: 14},
      {id: "blocks", type: "fill-extrusion", source: "streets", "source-layer": "building"},
      {id: "overlay", type: "fill-extrusion", source: "other", "source-layer": "building"},
      {id: "labels", type: "symbol", source: "streets", "source-layer": "transportation_name",
        layout: {"symbol-placement": "line", "text-field": ["get", "name_en"]}},
    ],
  };
  const result = walkingStyle(base);
  const numbers = result.layers.filter(l => l.type === "symbol" && l["source-layer"] === "housenumber");
  expect(numbers).toHaveLength(1);
  expect(numbers[0]).toMatchObject({source: "streets", filter: ["has", "housenumber"]});
  expect(result.layers.map(l => l.id)).toContain("overlay");
  expect(result.layers.map(l => l.id)).not.toContain("blocks");
  expect(result.layers.find(l => l.id === "footprints")?.maxzoom).toBeUndefined();
  expect(base.layers[0].maxzoom).toBe(14);
  expect(walkingStyle(result)).toEqual(result);
  const raster: StyleSpecification = {version: 8, sources: {}, layers: [{type: "background", id: "background"}]};
  expect(walkingStyle(raster)).toEqual(raster);
});
