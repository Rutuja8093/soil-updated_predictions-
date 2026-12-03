"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import type { Map as LeafletMap, GeoJSON as LeafletGeoJSON } from "leaflet";
import { Compass, Droplets, Globe, Maximize2, Minus, Plus } from "lucide-react";

export type BasemapType = "satellite" | "street" | "topo";
export type DepthMetricType = "dec_2026_depth_m" | "lgbm_may_2027_m";

interface HoveredGatProps {
  polygon_id: string;
  gat_no: string;
  display_label: string;
  dem_elevation_m_amsl: number | null;
  water_table_elev_dec26_m: number | null;
  dec_2026_depth_m: number | null;
  dec_2026_depth_ft: number | null;
  nov_2026_depth_m: number | null;
  nov_2026_depth_ft: number | null;
  lgbm_may_2027_m: number | null;
  lgbm_may_2027_ft: number | null;
  lgbm_nov_2027_m: number | null;
  lgbm_nov_2027_ft: number | null;
  seasonal_drop_m: number | null;
  seasonal_drop_ft: number | null;
  status_dec_2026: string;
  water_status: string;
  twi: number | null;
}

interface GroundwaterGatMapProps {
  geoJsonData: any;
  selectedPolygonId: string | null;
  onSelectGat: (polygonId: string) => void;
  isMr?: boolean;
}

function getDepthColor(depthM: number | null | undefined): { fill: string; border: string } {
  if (depthM == null || isNaN(depthM)) {
    return { fill: "#94a3b8", border: "#64748b" };
  }
  if (depthM <= 5.5) return { fill: "#10b981", border: "#047857" }; // Shallow / Safe
  if (depthM <= 7.5) return { fill: "#f59e0b", border: "#b45309" }; // Moderate
  return { fill: "#ef4444", border: "#b91c1c" }; // Deep / Summer Stress
}

const fmt = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined || isNaN(Number(v)) ? "—" : Number(v).toFixed(digits);

export const GroundwaterGatMap: React.FC<GroundwaterGatMapProps> = ({
  geoJsonData,
  selectedPolygonId,
  onSelectGat,
  isMr = false,
}) => {
  const mapContainerRef = useRef<HTMLDivElement>(null);
  const mapInstanceRef = useRef<LeafletMap | null>(null);
  const geojsonLayerRef = useRef<LeafletGeoJSON | null>(null);
  const tileLayerRef = useRef<any>(null);
  const layerByPolyRef = useRef<Record<string, any>>({});

  const [isMapReady, setIsMapReady] = useState(false);
  const [basemap, setBasemap] = useState<BasemapType>("satellite");
  const [metric, setMetric] = useState<DepthMetricType>("dec_2026_depth_m");
  const [hoveredGat, setHoveredGat] = useState<HoveredGatProps | null>(null);

  const selectedProps: HoveredGatProps | null = useMemo(() => {
    if (!geoJsonData?.features || !selectedPolygonId) return null;
    const feat = geoJsonData.features.find(
      (f: any) => f?.properties?.polygon_id === selectedPolygonId
    );
    return feat?.properties || null;
  }, [geoJsonData, selectedPolygonId]);

  // 1. Initialize Leaflet Map
  useEffect(() => {
    if (typeof window === "undefined" || !mapContainerRef.current) return;

    if (!mapInstanceRef.current) {
      import("leaflet").then((L) => {
        if (!mapContainerRef.current || mapInstanceRef.current) return;

        const map = L.map(mapContainerRef.current, {
          center: [18.148, 74.513],
          zoom: 14,
          minZoom: 12,
          maxZoom: 20,
          zoomControl: false,
        });

        const tile = L.tileLayer(
          "https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}",
          {
            maxZoom: 20,
            subdomains: ["mt0", "mt1", "mt2", "mt3"],
            attribution: "&copy; Google Satellite",
          }
        ).addTo(map);

        tileLayerRef.current = tile;
        mapInstanceRef.current = map;
        setIsMapReady(true);

        setTimeout(() => map.invalidateSize(), 200);
      });
    }

    return () => {
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
        setIsMapReady(false);
      }
    };
  }, []);

  // 2. Basemap Switcher
  useEffect(() => {
    if (!mapInstanceRef.current || !isMapReady || typeof window === "undefined") return;

    import("leaflet").then((L) => {
      const map = mapInstanceRef.current;
      if (!map) return;

      if (tileLayerRef.current) {
        map.removeLayer(tileLayerRef.current);
      }

      let url = "https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}";
      let attr = "&copy; Google Satellite";
      let subdomains: string[] | undefined = ["mt0", "mt1", "mt2", "mt3"];
      let maxZoom = 20;

      if (basemap === "street") {
        url = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
        attr = "&copy; OpenStreetMap contributors";
        subdomains = ["a", "b", "c"];
        maxZoom = 19;
      } else if (basemap === "topo") {
        url = "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png";
        attr = "&copy; OpenTopoMap";
        subdomains = ["a", "b", "c"];
        maxZoom = 17;
      }

      tileLayerRef.current = L.tileLayer(url, { maxZoom, subdomains, attribution: attr }).addTo(map);
      if (geojsonLayerRef.current) {
        geojsonLayerRef.current.bringToFront();
      }
    });
  }, [basemap, isMapReady]);

  // 3. Render 237 Gats GeoJSON Layer with Hover & Click
  useEffect(() => {
    if (!mapInstanceRef.current || !geoJsonData || !isMapReady || typeof window === "undefined") return;

    import("leaflet").then((L) => {
      const map = mapInstanceRef.current;
      if (!map) return;

      if (geojsonLayerRef.current) {
        map.removeLayer(geojsonLayerRef.current);
      }
      layerByPolyRef.current = {};

      const layer = L.geoJSON(geoJsonData, {
        style: (feature: any) => {
          const p: HoveredGatProps = feature?.properties || {};
          const isSelected = p.polygon_id === selectedPolygonId;
          const val = metric === "lgbm_may_2027_m" ? p.lgbm_may_2027_m : p.dec_2026_depth_m;
          const colors = getDepthColor(val);
          return {
            fillColor: colors.fill,
            color: isSelected ? "#ffffff" : colors.border,
            weight: isSelected ? 3.5 : 1.1,
            opacity: 1,
            fillOpacity: isSelected ? 0.85 : 0.58,
          };
        },
        onEachFeature: (feature: any, featLayer: any) => {
          const p: HoveredGatProps = feature?.properties || {};
          if (p.polygon_id) {
            layerByPolyRef.current[p.polygon_id] = featLayer;
          }

          featLayer.on({
            mouseover: (e: any) => {
              const target = e.target;
              target.setStyle({
                weight: 3.5,
                color: "#fde047",
                fillOpacity: 0.85,
              });
              target.bringToFront();
              setHoveredGat(p);
            },
            mouseout: (e: any) => {
              layer.resetStyle(e.target);
              if (selectedPolygonId && layerByPolyRef.current[selectedPolygonId]) {
                layerByPolyRef.current[selectedPolygonId].bringToFront();
              }
              setHoveredGat(null);
            },
            click: () => {
              if (p.polygon_id) {
                onSelectGat(p.polygon_id);
                try {
                  map.fitBounds(featLayer.getBounds(), { maxZoom: 17, padding: [60, 60] });
                } catch {
                  // ignore bounds failure
                }
              }
            },
          });
        },
      }).addTo(map);

      geojsonLayerRef.current = layer;

      if (selectedPolygonId && layerByPolyRef.current[selectedPolygonId]) {
        const selLayer = layerByPolyRef.current[selectedPolygonId];
        selLayer.bringToFront();
      } else {
        try {
          map.fitBounds(layer.getBounds(), { padding: [24, 24] });
        } catch {
          // ignore
        }
      }
    });
  }, [geoJsonData, isMapReady, metric, selectedPolygonId, onSelectGat]);

  const handleFitVillage = () => {
    const map = mapInstanceRef.current;
    const layer = geojsonLayerRef.current;
    if (map && layer) {
      map.fitBounds(layer.getBounds(), { padding: [24, 24] });
    }
  };

  const handleFocusSelected = () => {
    const map = mapInstanceRef.current;
    if (map && selectedPolygonId && layerByPolyRef.current[selectedPolygonId]) {
      map.fitBounds(layerByPolyRef.current[selectedPolygonId].getBounds(), {
        maxZoom: 17,
        padding: [60, 60],
      });
    }
  };

  const activeInfo = hoveredGat || selectedProps;

  return (
    <div className="bg-white rounded-2xl border border-[#E6E9E5] p-4 shadow-2xs space-y-3">
      {/* Map Header & Controls */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-extrabold text-[#0B4D2B] flex items-center gap-2">
            <Compass className="w-4 h-4 text-[#176B38]" />
            <span>
              {isMr
                ? "माळेगाव खुर्द गट नकाशा — गटावर कर्सर नेताच भूजल खोली पहा"
                : "Interactive Malegaon Khurd Gat Map — Hover Over Any Gat for Depth Values"}
            </span>
          </h2>
          <p className="text-[11px] text-[#4A6B67] mt-0.5">
            {isMr
              ? "कोणत्याही गटावर माउस न्या किंवा क्लिक करा (निवडलेला गट पांढऱ्या रेषेत ठळक केला आहे)."
              : "Move your cursor over any farm Gat polygon to inspect its live groundwater depth, summer forecast, and elevation. Click to select."}
          </p>
        </div>

        {/* Metric Toggle */}
        <div className="flex items-center gap-1.5 bg-[#F8FAF9] p-1 rounded-xl border border-[#E6E9E5] self-start sm:self-auto">
          <button
            type="button"
            onClick={() => setMetric("dec_2026_depth_m")}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-colors cursor-pointer ${
              metric === "dec_2026_depth_m"
                ? "bg-[#0B4D2B] text-white"
                : "text-[#4A6B67] hover:text-[#0B4D2B]"
            }`}
          >
            {isMr ? "डिसें २०२६ (सध्या)" : "Dec 2026 (Current)"}
          </button>
          <button
            type="button"
            onClick={() => setMetric("lgbm_may_2027_m")}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-colors cursor-pointer ${
              metric === "lgbm_may_2027_m"
                ? "bg-amber-700 text-white"
                : "text-[#4A6B67] hover:text-[#0B4D2B]"
            }`}
          >
            {isMr ? "मे २०२७ (उन्हाळा)" : "May 2027 (Summer)"}
          </button>
        </div>
      </div>

      {/* Map Canvas Container */}
      <div className="relative w-full h-[500px] rounded-2xl overflow-hidden border border-[#CBD5E1] bg-slate-900">
        <div ref={mapContainerRef} className="w-full h-full z-0" />

        {/* Top-Left Basemap + Focus Controls */}
        <div className="absolute top-3 left-3 z-[400] flex flex-wrap items-center gap-1.5">
          <div className="flex items-center bg-white/95 backdrop-blur rounded-xl shadow-md border border-stone-200 p-1 text-[11px] font-bold">
            {(["satellite", "street", "topo"] as BasemapType[]).map((b) => (
              <button
                key={b}
                type="button"
                onClick={() => setBasemap(b)}
                className={`px-2 py-1 rounded-lg capitalize cursor-pointer ${
                  basemap === b ? "bg-[#0B4D2B] text-white" : "text-stone-700 hover:bg-stone-100"
                }`}
              >
                {b}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={handleFocusSelected}
            title="Zoom to Selected Gat"
            className="px-2.5 py-1.5 rounded-xl bg-white/95 backdrop-blur shadow-md border border-stone-200 text-[11px] font-bold text-[#0B4D2B] hover:bg-emerald-50 flex items-center gap-1 cursor-pointer"
          >
            <Globe className="w-3.5 h-3.5" />
            <span>{selectedProps ? selectedProps.display_label : "Selected Gat"}</span>
          </button>

          <button
            type="button"
            onClick={handleFitVillage}
            title="Show All 237 Gats"
            className="px-2.5 py-1.5 rounded-xl bg-white/95 backdrop-blur shadow-md border border-stone-200 text-[11px] font-bold text-stone-700 hover:bg-stone-100 flex items-center gap-1 cursor-pointer"
          >
            <Maximize2 className="w-3.5 h-3.5" />
            <span>All Village</span>
          </button>
        </div>

        {/* Top-Right Live Hover Card */}
        {activeInfo && (
          <div className="absolute top-3 right-3 z-[400] w-72 bg-slate-950/90 backdrop-blur-md text-white rounded-2xl border border-white/15 p-3.5 shadow-2xl pointer-events-none">
            <div className="flex items-center justify-between border-b border-white/15 pb-2 mb-2.5">
              <div>
                <p className="text-[10px] uppercase tracking-wider font-bold text-sky-300">
                  {hoveredGat
                    ? isMr
                      ? "गट माहिती (Hover)"
                      : "Hovering Gat"
                    : isMr
                    ? "निवडलेला गट"
                    : "Selected Gat"}
                </p>
                <p className="text-base font-extrabold text-white leading-tight">
                  {activeInfo.display_label}
                </p>
              </div>
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                  (activeInfo.dec_2026_depth_m ?? 9) <= 5.5
                    ? "bg-emerald-500/20 text-emerald-300 border border-emerald-400/40"
                    : (activeInfo.dec_2026_depth_m ?? 9) <= 7.5
                    ? "bg-amber-500/20 text-amber-300 border border-amber-400/40"
                    : "bg-rose-500/20 text-rose-300 border border-rose-400/40"
                }`}
              >
                {activeInfo.status_dec_2026 || "Verified"}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="bg-white/10 rounded-xl p-2">
                <p className="text-[10px] text-slate-300 font-semibold flex items-center gap-1">
                  <Droplets className="w-3 h-3 text-sky-400" /> Dec 2026 (Now)
                </p>
                <p className="text-sm font-extrabold text-sky-300 mt-0.5">
                  {fmt(activeInfo.dec_2026_depth_m)} m
                </p>
                <p className="text-[10px] text-slate-300">{fmt(activeInfo.dec_2026_depth_ft, 1)} ft bgl</p>
              </div>

              <div className="bg-white/10 rounded-xl p-2">
                <p className="text-[10px] text-slate-300 font-semibold">May 2027 (Summer)</p>
                <p className="text-sm font-extrabold text-amber-300 mt-0.5">
                  {fmt(activeInfo.lgbm_may_2027_m)} m
                </p>
                <p className="text-[10px] text-slate-300">{fmt(activeInfo.lgbm_may_2027_ft, 1)} ft bgl</p>
              </div>

              <div className="bg-white/10 rounded-xl p-2">
                <p className="text-[10px] text-slate-300 font-semibold">Nov 2027 (Recharge)</p>
                <p className="text-sm font-extrabold text-emerald-300 mt-0.5">
                  {fmt(activeInfo.lgbm_nov_2027_m)} m
                </p>
                <p className="text-[10px] text-slate-300">{fmt(activeInfo.lgbm_nov_2027_ft, 1)} ft bgl</p>
              </div>

              <div className="bg-white/10 rounded-xl p-2">
                <p className="text-[10px] text-slate-300 font-semibold">Seasonal Drop</p>
                <p className="text-sm font-extrabold text-rose-300 mt-0.5">
                  +{fmt(activeInfo.seasonal_drop_m)} m
                </p>
                <p className="text-[10px] text-slate-300">+{fmt(activeInfo.seasonal_drop_ft, 1)} ft</p>
              </div>
            </div>

            <div className="mt-2.5 pt-2 border-t border-white/15 flex items-center justify-between text-[10.5px] text-slate-300">
              <span>DEM: <strong className="text-white">{fmt(activeInfo.dem_elevation_m_amsl, 1)} m</strong></span>
              <span>Water Elev: <strong className="text-white">{fmt(activeInfo.water_table_elev_dec26_m, 1)} m</strong></span>
              <span>TWI: <strong className="text-white">{fmt(activeInfo.twi, 1)}</strong></span>
            </div>
          </div>
        )}

        {/* Bottom-Left Legend */}
        <div className="absolute bottom-3 left-3 z-[400] bg-white/95 backdrop-blur rounded-xl shadow-md border border-stone-200 px-3 py-2 text-[10.5px] flex flex-wrap items-center gap-3">
          <span className="font-extrabold text-[#0B4D2B]">Depth Below Ground:</span>
          <span className="flex items-center gap-1 font-semibold text-stone-700">
            <span className="w-3 h-3 rounded-sm bg-[#10b981] inline-block" /> Shallow (&le; 5.5 m)
          </span>
          <span className="flex items-center gap-1 font-semibold text-stone-700">
            <span className="w-3 h-3 rounded-sm bg-[#f59e0b] inline-block" /> Moderate (5.5–7.5 m)
          </span>
          <span className="flex items-center gap-1 font-semibold text-stone-700">
            <span className="w-3 h-3 rounded-sm bg-[#ef4444] inline-block" /> Deep (&gt; 7.5 m)
          </span>
        </div>

        {/* Bottom-Right Zoom Controls */}
        <div className="absolute bottom-3 right-3 z-[400] flex flex-col bg-white/95 backdrop-blur rounded-xl shadow-md border border-stone-200 overflow-hidden">
          <button
            type="button"
            onClick={() => mapInstanceRef.current?.zoomIn()}
            className="p-2 hover:bg-stone-100 text-stone-700 border-b border-stone-200 cursor-pointer"
            title="Zoom In"
          >
            <Plus className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => mapInstanceRef.current?.zoomOut()}
            className="p-2 hover:bg-stone-100 text-stone-700 cursor-pointer"
            title="Zoom Out"
          >
            <Minus className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};
