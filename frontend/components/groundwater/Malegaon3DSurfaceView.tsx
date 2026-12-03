"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";

interface Malegaon3DSurfaceViewProps {
  activeGatNo: string;
  isMr?: boolean;
}

type SeasonKey = "dec_2026" | "may_2027" | "nov_2027";

interface GatPoint {
  gatNo: string;
  label: string;
  lon: number;
  lat: number;
  dec2026: number;
  may2027: number;
  nov2027: number;
}

const BLUE_STOPS: [number, [number, number, number]][] = [
  [0.0, [30, 58, 138]],   // #1e3a8a (Low depth - Dark Blue)
  [0.33, [29, 78, 216]],  // #1d4ed8
  [0.66, [2, 132, 199]],  // #0284c7
  [1.0, [125, 211, 252]], // #7dd3fc (Max depth - Light Blue)
];

function sampleBlueScale(t: number): string {
  const clamped = Math.max(0, Math.min(1, t));
  let i = 0;
  while (i < BLUE_STOPS.length - 1 && BLUE_STOPS[i + 1][0] <= clamped) i++;
  const [t0, c0] = BLUE_STOPS[i];
  const [t1, c1] = BLUE_STOPS[Math.min(i + 1, BLUE_STOPS.length - 1)];
  const f = t1 === t0 ? 0 : (clamped - t0) / (t1 - t0);
  const r = Math.round(c0[0] + (c1[0] - c0[0]) * f);
  const g = Math.round(c0[1] + (c1[1] - c0[1]) * f);
  const b = Math.round(c0[2] + (c1[2] - c0[2]) * f);
  return `rgb(${r},${g},${b})`;
}

function pointInRing(x: number, y: number, ring: number[][]): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0], yi = ring[i][1];
    const xj = ring[j][0], yj = ring[j][1];
    const intersect = yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi + 1e-12) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

export const Malegaon3DSurfaceView: React.FC<Malegaon3DSurfaceViewProps> = ({
  activeGatNo,
  isMr = false,
}) => {
  const canvas2dRef = useRef<HTMLCanvasElement | null>(null);
  const canvas3dRef = useRef<HTMLCanvasElement | null>(null);
  const [season, setSeason] = useState<SeasonKey>("dec_2026");
  const [orbit, setOrbit] = useState<{ yaw: number; pitch: number }>({ yaw: -0.58, pitch: 0.52 });
  const dragRef = useRef<{ active: boolean; x: number; y: number }>({ active: false, x: 0, y: 0 });
  const [hoverInfo, setHoverInfo] = useState<{ x: number; y: number; depthM: number; nearestGat: string } | null>(null);

  const [geoData, setGeoData] = useState<any>(null);
  const [gatPoints, setGatPoints] = useState<GatPoint[]>([]);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      fetch("/data/malegaon_plots.geojson").then((r) => r.json()),
      fetch("/api/v1/groundwater/summary").then((r) => r.json()),
    ])
      .then(([geojson, summary]) => {
        if (cancelled) return;
        const depthMap: Record<string, { dec: number; may: number; nov: number; label: string }> = {};
        for (const g of summary?.gats || []) {
          const k = String(g.gat_no || "").trim().toLowerCase();
          if (k && g.dec_2026_depth_m != null && !(k in depthMap)) {
            depthMap[k] = {
              dec: Number(g.dec_2026_depth_m),
              may: Number(g.lgbm_may_2027_m ?? g.dec_2026_depth_m),
              nov: Number(g.lgbm_nov_2027_m ?? g.dec_2026_depth_m),
              label: g.display_label || `Gat ${g.gat_no}`,
            };
          }
        }

        const pts: GatPoint[] = [];
        for (const f of geojson?.features || []) {
          const gRaw = String(f?.properties?.gat_no || "").trim();
          const k = gRaw.toLowerCase();
          const base = k.match(/^\d+/)?.[0] || k;
          const info = depthMap[k] || depthMap[base];
          const c = f?.properties?.centroid;
          if (info && Array.isArray(c) && c.length >= 2) {
            pts.push({
              gatNo: gRaw,
              label: info.label,
              lon: Number(c[0]),
              lat: Number(c[1]),
              dec2026: info.dec,
              may2027: info.may,
              nov2027: info.nov,
            });
          }
        }

        setGeoData(geojson);
        setGatPoints(pts);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const getDepth = (p: GatPoint) =>
    season === "may_2027" ? p.may2027 : season === "nov_2027" ? p.nov2027 : p.dec2026;

  // Build IDW 48x48 grid masked to Malegaon Khurd polygons
  const grid = useMemo(() => {
    if (!geoData?.features?.length || gatPoints.length === 0) return null;

    const rings: number[][][] = [];
    let minLon = Infinity, maxLon = -Infinity, minLat = Infinity, maxLat = -Infinity;
    for (const f of geoData.features) {
      const geom = f?.geometry;
      if (!geom) continue;
      const polyRings =
        geom.type === "Polygon"
          ? [geom.coordinates[0]]
          : geom.type === "MultiPolygon"
            ? geom.coordinates.map((p: number[][][]) => p[0])
            : [];
      for (const r of polyRings) {
        if (!Array.isArray(r) || r.length < 3) continue;
        rings.push(r);
        for (const pt of r) {
          if (pt[0] < minLon) minLon = pt[0];
          if (pt[0] > maxLon) maxLon = pt[0];
          if (pt[1] < minLat) minLat = pt[1];
          if (pt[1] > maxLat) maxLat = pt[1];
        }
      }
    }

    const N = 48;
    const vals = gatPoints.map(getDepth);
    const minD = Math.min(...vals);
    const maxD = Math.max(...vals);

    const cells: { valid: boolean; depth: number; lon: number; lat: number; nearest: string }[][] = [];
    for (let j = 0; j < N; j++) {
      const row: { valid: boolean; depth: number; lon: number; lat: number; nearest: string }[] = [];
      const lat = maxLat - (j / (N - 1)) * (maxLat - minLat);
      for (let i = 0; i < N; i++) {
        const lon = minLon + (i / (N - 1)) * (maxLon - minLon);
        let inside = false;
        for (const r of rings) {
          if (pointInRing(lon, lat, r)) {
            inside = true;
            break;
          }
        }
        let depth = minD;
        let nearest = "";
        if (inside) {
          let wSum = 0;
          let vSum = 0;
          let bestD2 = Infinity;
          for (const p of gatPoints) {
            const dx = lon - p.lon;
            const dy = lat - p.lat;
            const d2 = dx * dx + dy * dy + 1e-10;
            if (d2 < bestD2) {
              bestD2 = d2;
              nearest = p.label;
            }
            const w = 1 / (d2 * Math.sqrt(d2));
            wSum += w;
            vSum += w * getDepth(p);
          }
          depth = vSum / wSum;
        }
        row.push({ valid: inside, depth, lon, lat, nearest });
      }
      cells.push(row);
    }

    const activeClean = String(activeGatNo).replace(/^gat\s*/i, "").trim().toLowerCase();
    const activePt =
      gatPoints.find((p) => p.gatNo.toLowerCase() === activeClean) ||
      gatPoints.find((p) => (p.gatNo.toLowerCase().match(/^\d+/)?.[0] || "") === activeClean) ||
      null;

    return { N, cells, minD, maxD, minLon, maxLon, minLat, maxLat, activePt };
  }, [geoData, gatPoints, activeGatNo, season]);

  // Draw Left: 2D Filled Contour Map + Vertical Colorbar
  useEffect(() => {
    if (!grid || !canvas2dRef.current) return;
    const canvas = canvas2dRef.current;
    const rect = canvas.parentElement?.getBoundingClientRect();
    if (!rect) return;
    const w = Math.max(260, rect.width);
    const h = 390;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const { N, cells, minD, maxD, minLon, maxLon, minLat, maxLat, activePt } = grid;
    const barW = 16;
    const mapW = w - 74;
    const mapH = h - 36;
    const padX = 14;
    const padY = 22;

    const bands = 10;
    const cw = mapW / (N - 1);
    const ch = mapH / (N - 1);

    for (let j = 0; j < N - 1; j++) {
      for (let i = 0; i < N - 1; i++) {
        const c = cells[j][i];
        if (!c.valid) continue;
        const norm = (c.depth - minD) / Math.max(0.01, maxD - minD);
        const quant = Math.floor(norm * bands) / bands;
        ctx.fillStyle = sampleBlueScale(quant);
        ctx.fillRect(padX + i * cw, padY + j * ch, cw + 0.8, ch + 0.8);

        const right = cells[j][i + 1];
        const down = cells[j + 1][i];
        const qR = right.valid ? Math.floor(((right.depth - minD) / Math.max(0.01, maxD - minD)) * bands) : -1;
        const qD = down.valid ? Math.floor(((down.depth - minD) / Math.max(0.01, maxD - minD)) * bands) : -1;
        const qC = Math.floor(norm * bands);
        if ((right.valid && qR !== qC) || (down.valid && qD !== qC)) {
          ctx.fillStyle = "rgba(15, 23, 42, 0.32)";
          ctx.fillRect(padX + i * cw, padY + j * ch, 1.1, 1.1);
        }
      }
    }

    if (activePt) {
      const px = padX + ((activePt.lon - minLon) / (maxLon - minLon)) * mapW;
      const py = padY + ((maxLat - activePt.lat) / (maxLat - minLat)) * mapH;
      ctx.beginPath();
      ctx.arc(px, py, 5.5, 0, Math.PI * 2);
      ctx.fillStyle = "#facc15";
      ctx.fill();
      ctx.strokeStyle = "#0f172a";
      ctx.lineWidth = 1.8;
      ctx.stroke();

      ctx.font = "bold 10.5px system-ui, sans-serif";
      ctx.fillStyle = "#0f172a";
      ctx.fillText(activePt.label, px + 8, py + 3);
    }

    const bx = w - 52;
    const by = 26;
    const bh = h - 56;
    for (let k = 0; k < bands; k++) {
      const t = 1 - k / (bands - 1);
      ctx.fillStyle = sampleBlueScale(t);
      ctx.fillRect(bx, by + (k * bh) / bands, barW, bh / bands + 0.5);
    }
    ctx.strokeStyle = "#334155";
    ctx.lineWidth = 1;
    ctx.strokeRect(bx, by, barW, bh);

    ctx.font = "600 9.5px system-ui, sans-serif";
    ctx.fillStyle = "#334155";
    for (let k = 0; k <= 5; k++) {
      const val = maxD - (k / 5) * (maxD - minD);
      const ly = by + (k / 5) * bh + 3;
      ctx.fillText(`${val.toFixed(1)}m`, bx + barW + 4, ly);
    }
    ctx.font = "bold 10px system-ui, sans-serif";
    ctx.fillStyle = "#0B4D2B";
    ctx.fillText("2D Contour (Hover to inspect)", padX, 14);
  }, [grid]);

  // Draw Right: 3D Surfer-Style Wireframe / Surface Block on Gridded Base
  useEffect(() => {
    if (!grid || !canvas3dRef.current) return;
    const canvas = canvas3dRef.current;
    const rect = canvas.parentElement?.getBoundingClientRect();
    if (!rect) return;
    const w = Math.max(280, rect.width);
    const h = 390;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const { N, cells, minD, maxD, minLon, maxLon, minLat, maxLat, activePt } = grid;
    const cosY = Math.cos(orbit.yaw);
    const sinY = Math.sin(orbit.yaw);
    const cosP = Math.cos(orbit.pitch);
    const sinP = Math.sin(orbit.pitch);

    const scale = Math.min(w, h) * 0.36;
    const cx = w * 0.52;
    const cy = h * 0.56;

    const project = (nx: number, ny: number, nz: number) => {
      const rx = nx * cosY - nz * sinY;
      const rz = nx * sinY + nz * cosY;
      const ry = -ny * cosP + rz * sinP;
      return {
        x: cx + rx * scale,
        y: cy + ry * scale,
        rz,
      };
    };

    ctx.strokeStyle = "rgba(100, 116, 139, 0.35)";
    ctx.lineWidth = 0.8;
    const gridLines = 10;
    for (let k = 0; k <= gridLines; k++) {
      const t = -1 + (2 * k) / gridLines;
      const a1 = project(t, 0, -1);
      const a2 = project(t, 0, 1);
      ctx.beginPath();
      ctx.moveTo(a1.x, a1.y);
      ctx.lineTo(a2.x, a2.y);
      ctx.stroke();

      const b1 = project(-1, 0, t);
      const b2 = project(1, 0, t);
      ctx.beginPath();
      ctx.moveTo(b1.x, b1.y);
      ctx.lineTo(b2.x, b2.y);
      ctx.stroke();
    }

    const zBot = project(-1.05, 0, -1.05);
    const zTop = project(-1.05, 0.9, -1.05);
    ctx.beginPath();
    ctx.moveTo(zBot.x, zBot.y);
    ctx.lineTo(zTop.x, zTop.y);
    ctx.strokeStyle = "#334155";
    ctx.lineWidth = 1.4;
    ctx.stroke();
    ctx.font = "600 9.5px system-ui, sans-serif";
    ctx.fillStyle = "#334155";
    ctx.fillText(`${minD.toFixed(1)}m`, zTop.x - 32, zTop.y + 4);
    ctx.fillText(`${maxD.toFixed(1)}m`, zBot.x - 32, zBot.y + 4);

    const depthToH = (d: number) => 0.25 + (1 - (d - minD) / Math.max(0.01, maxD - minD)) * 0.65;

    const quads: { z: number; pts: { x: number; y: number }[]; fill: string; stroke: string }[] = [];
    for (let j = 0; j < N - 1; j++) {
      for (let i = 0; i < N - 1; i++) {
        const c00 = cells[j][i];
        const c10 = cells[j][i + 1];
        const c11 = cells[j + 1][i + 1];
        const c01 = cells[j + 1][i];
        if (!c00.valid || !c10.valid || !c11.valid || !c01.valid) continue;

        const x0 = -1 + (2 * i) / (N - 1);
        const x1 = -1 + (2 * (i + 1)) / (N - 1);
        const z0 = -1 + (2 * j) / (N - 1);
        const z1 = -1 + (2 * (j + 1)) / (N - 1);

        const p00 = project(x0, depthToH(c00.depth), z0);
        const p10 = project(x1, depthToH(c10.depth), z0);
        const p11 = project(x1, depthToH(c11.depth), z1);
        const p01 = project(x0, depthToH(c01.depth), z1);

        const avgD = (c00.depth + c10.depth + c11.depth + c01.depth) / 4;
        const norm = (avgD - minD) / Math.max(0.01, maxD - minD);
        const quant = Math.floor(norm * 10) / 10;

        quads.push({
          z: (p00.rz + p10.rz + p11.rz + p01.rz) / 4,
          pts: [p00, p10, p11, p01],
          fill: sampleBlueScale(quant),
          stroke: "rgba(15, 23, 42, 0.14)",
        });

        const edges: [boolean, { x: number; y: number; rz: number }, { x: number; y: number; rz: number }, number, number, number, number][] = [
          [j === 0 || !cells[j - 1][i].valid, p00, p10, x0, z0, x1, z0],
          [j === N - 2 || !cells[j + 1][i].valid, p01, p11, x0, z1, x1, z1],
          [i === 0 || !cells[j][i - 1].valid, p00, p01, x0, z0, x0, z1],
          [i === N - 2 || !cells[j][i + 1].valid, p10, p11, x1, z0, x1, z1],
        ];
        for (const [isEdge, tA, tB, bx0, bz0, bx1, bz1] of edges) {
          if (!isEdge) continue;
          const bA = project(bx0, 0, bz0);
          const bB = project(bx1, 0, bz1);
          quads.push({
            z: (tA.rz + tB.rz) / 2 - 0.01,
            pts: [tA, tB, bB, bA],
            fill: "#f8fafc",
            stroke: "rgba(100, 116, 139, 0.45)",
          });
        }
      }
    }

    quads.sort((a, b) => a.z - b.z);
    ctx.lineWidth = 0.6;
    for (const q of quads) {
      ctx.beginPath();
      q.pts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p.x, p.y) : ctx.lineTo(p.x, p.y)));
      ctx.closePath();
      ctx.fillStyle = q.fill;
      ctx.fill();
      ctx.strokeStyle = q.stroke;
      ctx.stroke();
    }

    if (activePt) {
      const d = getDepth(activePt);
      const nx = -1 + ((activePt.lon - minLon) / (maxLon - minLon)) * 2;
      const nz = -1 + ((maxLat - activePt.lat) / (maxLat - minLat)) * 2;
      const pSurf = project(nx, depthToH(d), nz);
      const pPin = project(nx, depthToH(d) + 0.16, nz);
      ctx.beginPath();
      ctx.moveTo(pSurf.x, pSurf.y);
      ctx.lineTo(pPin.x, pPin.y);
      ctx.strokeStyle = "#0f172a";
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(pPin.x, pPin.y, 4.5, 0, Math.PI * 2);
      ctx.fillStyle = "#facc15";
      ctx.fill();
      ctx.stroke();

      ctx.font = "bold 10.5px system-ui, sans-serif";
      ctx.fillStyle = "#0f172a";
      ctx.fillText(`${activePt.label} (${d.toFixed(2)}m)`, pPin.x + 7, pPin.y + 3);
    }

    ctx.font = "bold 10px system-ui, sans-serif";
    ctx.fillStyle = "#0B4D2B";
    ctx.fillText("3D Surface Block (Drag to rotate)", 12, 14);
  }, [grid, orbit, season]);

  const handle2dHover = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!grid || !canvas2dRef.current) return;
    const rect = canvas2dRef.current.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const w = rect.width;
    const h = rect.height;
    const mapW = w - 74;
    const mapH = h - 36;
    const padX = 14;
    const padY = 22;
    const i = Math.round(((mx - padX) / mapW) * (grid.N - 1));
    const j = Math.round(((my - padY) / mapH) * (grid.N - 1));
    if (i >= 0 && i < grid.N && j >= 0 && j < grid.N && grid.cells[j][i].valid) {
      const c = grid.cells[j][i];
      setHoverInfo({ x: mx, y: my, depthM: c.depth, nearestGat: c.nearest });
    } else {
      setHoverInfo(null);
    }
  };

  if (loading) {
    return (
      <div className="h-[400px] flex items-center justify-center text-xs font-semibold text-[#4A6B67] bg-[#F8FAF9] rounded-xl border border-[#CBD5E1]">
        {isMr ? "माळेगाव खुर्द 3D भूजल नकाशा लोड होत आहे..." : "Generating Malegaon Khurd 2D Contour & 3D Surface..."}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* Season / Scenario Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-[#F8FAF9] border border-[#E6E9E5] rounded-xl px-3 py-2">
        <span className="text-[11px] font-bold text-[#0B4D2B]">
          {isMr ? "हंगाम निवडा:" : "Season / Scenario:"}
        </span>
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { key: "dec_2026" as SeasonKey, label: "Dec 2026 (Current)" },
            { key: "may_2027" as SeasonKey, label: "May 2027 (Peak Summer)" },
            { key: "nov_2027" as SeasonKey, label: "Nov 2027 (Post-Monsoon)" },
          ].map((opt) => (
            <button
              key={opt.key}
              type="button"
              onClick={() => setSeason(opt.key)}
              className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border cursor-pointer ${
                season === opt.key
                  ? "bg-[#0B4D2B] text-white border-[#0B4D2B]"
                  : "bg-white text-[#4A6B67] border-[#CBD5E1] hover:text-[#0B4D2B]"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
        {/* Left: 2D Contour Map + Colorbar + Hover */}
        <div className="lg:col-span-5 relative rounded-xl border border-[#CBD5E1] bg-white overflow-hidden h-[390px]">
          <canvas
            ref={canvas2dRef}
            onMouseMove={handle2dHover}
            onMouseLeave={() => setHoverInfo(null)}
            className="w-full h-full block cursor-crosshair"
          />
          {hoverInfo && (
            <div
              className="pointer-events-none absolute z-10 bg-white/95 border border-[#CBD5E1] rounded-lg px-2.5 py-1.5 text-[11px] shadow-md"
              style={{ left: Math.min(hoverInfo.x + 12, 220), top: Math.max(8, hoverInfo.y - 44) }}
            >
              <div className="font-extrabold text-[#0B4D2B]">{hoverInfo.nearestGat}</div>
              <div className="text-[#4A6B67]">
                Depth: <strong className="text-[#0284c7]">{hoverInfo.depthM.toFixed(2)} m</strong> (
                {(hoverInfo.depthM * 3.28084).toFixed(1)} ft)
              </div>
            </div>
          )}
        </div>

        {/* Right: 3D Surfer-Style Surface Mesh */}
        <div
          className="lg:col-span-7 rounded-xl border border-[#CBD5E1] bg-white overflow-hidden h-[390px] cursor-grab active:cursor-grabbing select-none"
          onMouseDown={(e) => {
            dragRef.current = { active: true, x: e.clientX, y: e.clientY };
          }}
          onMouseMove={(e) => {
            if (!dragRef.current.active) return;
            const dx = e.clientX - dragRef.current.x;
            const dy = e.clientY - dragRef.current.y;
            dragRef.current = { active: true, x: e.clientX, y: e.clientY };
            setOrbit((prev) => ({
              yaw: prev.yaw + dx * 0.008,
              pitch: Math.max(0.18, Math.min(1.15, prev.pitch + dy * 0.008)),
            }));
          }}
          onMouseUp={() => {
            dragRef.current.active = false;
          }}
          onMouseLeave={() => {
            dragRef.current.active = false;
          }}
        >
          <canvas ref={canvas3dRef} className="w-full h-full block" />
        </div>
      </div>
    </div>
  );
};
