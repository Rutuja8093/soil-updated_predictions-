import { NextRequest, NextResponse } from "next/server";
import path from "path";
import fs from "fs";

export const dynamic = "force-dynamic";

function resolveBackendUrl(): string {
  let backendUrl =
    process.env.BACKEND_URL ||
    process.env.BACKEND_INTERNAL_URL ||
    (process.env.VERCEL_URL ? `https://${process.env.VERCEL_URL}` : "http://127.0.0.1:8000");
  if (backendUrl && !backendUrl.startsWith("http://") && !backendUrl.startsWith("https://")) {
    backendUrl = `https://${backendUrl}`;
  }
  return backendUrl;
}

function serveDiskFallback(cleanGat: string): NextResponse {
  const publicDir = path.resolve(process.cwd(), "public", "data", "cadastre_thumbnails");
  const thumbPath = path.join(publicDir, `gat_${cleanGat}.png`);
  const fallbackPath = path.join(publicDir, "gat_35.png");

  if (fs.existsSync(thumbPath)) {
    try {
      const stats = fs.statSync(thumbPath);
      if (stats.size > 40000 || cleanGat === "37") {
        const fileBuffer = fs.readFileSync(thumbPath);
        return new NextResponse(fileBuffer, {
          status: 200,
          headers: {
            "Content-Type": "image/png",
            "Cache-Control": "public, max-age=300",
          },
        });
      }
    } catch (_) {}
  }

  if (fs.existsSync(fallbackPath)) {
    const fileBuffer = fs.readFileSync(fallbackPath);
    return new NextResponse(fileBuffer, {
      status: 200,
      headers: {
        "Content-Type": "image/png",
        "Cache-Control": "public, max-age=300",
      },
    });
  }

  return new NextResponse("Image not found", { status: 404 });
}

export async function GET(
  request: NextRequest,
  { params }: { params: { gat: string } }
) {
  const cleanGat = (params.gat || "35").replace(/[^\d]/g, "") || "35";
  const polygonParam = request.nextUrl.searchParams.get("polygon");
  const plotName = request.nextUrl.searchParams.get("plot_name");
  const areaAcres = request.nextUrl.searchParams.get("area_acres");

  // Always fetch dynamic Gat / Polygon satellite boundary image from backend first
  try {
    const targetUrl = new URL(`/api/v1/reports/boundary-image/${encodeURIComponent(cleanGat)}`, resolveBackendUrl());
    if (polygonParam) targetUrl.searchParams.set("polygon", polygonParam);
    if (plotName) targetUrl.searchParams.set("plot_name", plotName);
    if (areaAcres) targetUrl.searchParams.set("area_acres", areaAcres);

    const backendRes = await fetch(targetUrl.toString(), {
      method: "GET",
      cache: polygonParam ? "no-store" : "default",
      signal: AbortSignal.timeout(15000),
    });

    if (backendRes.ok) {
      const imgBuffer = await backendRes.arrayBuffer();
      if (imgBuffer.byteLength > 500) {
        return new NextResponse(imgBuffer, {
          status: 200,
          headers: {
            "Content-Type": "image/png",
            "Cache-Control": polygonParam ? "no-store" : "public, max-age=300",
          },
        });
      }
    }
  } catch (err) {
    console.warn(`Backend boundary image proxy failed for Gat ${cleanGat}:`, err);
  }

  return serveDiskFallback(cleanGat);
}

export async function POST(
  request: NextRequest,
  { params }: { params: { gat: string } }
) {
  const cleanGat = (params.gat || "35").replace(/[^\d]/g, "") || "35";
  let body: Record<string, any> = {};
  try {
    body = await request.json();
  } catch (_) {}

  try {
    const targetUrl = new URL(`/api/v1/reports/boundary-image/${encodeURIComponent(cleanGat)}`, resolveBackendUrl());
    const backendRes = await fetch(targetUrl.toString(), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
    });
    if (backendRes.ok) {
      const imgBuffer = await backendRes.arrayBuffer();
      if (imgBuffer.byteLength > 500) {
        return new NextResponse(imgBuffer, {
          status: 200,
          headers: {
            "Content-Type": "image/png",
            "Cache-Control": "no-store",
          },
        });
      }
    }
  } catch (err) {
    console.warn(`POST boundary image proxy failed for Gat ${cleanGat}:`, err);
  }

  return serveDiskFallback(cleanGat);
}
