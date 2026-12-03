import { NextRequest, NextResponse } from "next/server";
import { generatePdfFallback } from "@/lib/pdfGeneratorFallback";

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

async function handleSoilHealthCardPdfRequest(
  request: NextRequest,
  params: {
    fieldId: string;
    lang: string;
    token?: string;
    farmerName?: string;
    farmerId?: string;
    polygon?: [number, number][] | null;
    plotName?: string;
  }
): Promise<NextResponse> {
  const { fieldId, lang, token, farmerId, polygon, plotName } = params;
  let farmerName = params.farmerName || "";
  if (farmerName) {
    const { translateFarmerName } = await import("@/i18n/marathiHelper");
    farmerName = translateFarmerName(farmerName, lang === "mr");
  }
  const hasPolygon = Array.isArray(polygon) && polygon.length >= 3;

  // 1. First, attempt to proxy via live backend HTTP server
  try {
    const targetUrl = new URL(`/api/v1/reports/${encodeURIComponent(fieldId)}/soil-health-card/pdf`, resolveBackendUrl());
    const headers: Record<string, string> = {};
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    let backendRes: Response;
    if (hasPolygon) {
      headers["Content-Type"] = "application/json";
      backendRes = await fetch(targetUrl.toString(), {
        method: "POST",
        headers,
        body: JSON.stringify({
          lang,
          farmer_name: farmerName || undefined,
          polygon,
          plot_name: plotName || undefined,
        }),
        cache: "no-store",
        signal: AbortSignal.timeout(30000),
      });
    } else {
      targetUrl.searchParams.set("lang", lang);
      if (token) {
        targetUrl.searchParams.set("token", token);
      }
      if (farmerName) {
        targetUrl.searchParams.set("farmer_name", farmerName);
      }
      if (farmerId) {
        targetUrl.searchParams.set("farmer_id", farmerId);
      }

      backendRes = await fetch(targetUrl.toString(), {
        method: "GET",
        headers,
        cache: "no-store",
        signal: AbortSignal.timeout(30000),
      });
    }

    if (backendRes.ok) {
      const pdfBuffer = await backendRes.arrayBuffer();
      const dispositionHeader = backendRes.headers.get("content-disposition");

      const { formatReportDateIndia } = await import("@/lib/dateUtils");
      const liveDate = formatReportDateIndia();
      let cleanFilename = `SoilPilot_Soil_Health_Card_Gat_${String(fieldId).replace(/^demo-field-gat-/, "")}_${liveDate}.pdf`;
      if (dispositionHeader) {
        const match = /filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/i.exec(dispositionHeader);
        if (match && match[1]) {
          const extracted = match[1].replace(/['"]/g, "").trim();
          if (extracted) {
            cleanFilename = extracted.toLowerCase().endsWith(".pdf") ? extracted : `${extracted}.pdf`;
          }
        }
      }

      return new NextResponse(pdfBuffer, {
        status: 200,
        headers: {
          "Content-Type": "application/pdf",
          "Content-Disposition": `attachment; filename="${cleanFilename}"`,
          "Access-Control-Expose-Headers": "Content-Disposition",
          "Content-Length": pdfBuffer.byteLength.toString(),
          "Cache-Control": "no-cache, no-store, must-revalidate",
          "Pragma": "no-cache",
          "Expires": "0",
        },
      });
    }
  } catch (err: any) {
    console.warn("Backend HTTP proxy unreachable, attempting local generator fallback:", err.message);
  }

  // 2. Standalone generator fallback: directly invokes the Python PDF engine
  try {
    const { buffer, filename } = await generatePdfFallback({
      type: "soil-health-card",
      fieldId,
      lang,
      farmerName,
      baseUrl: request.nextUrl.origin || "http://localhost:3000",
    });

    return new NextResponse(new Uint8Array(buffer), {
      status: 200,
      headers: {
        "Content-Type": "application/pdf",
        "Content-Disposition": `attachment; filename="${filename}"`,
        "Access-Control-Expose-Headers": "Content-Disposition",
        "Content-Length": buffer.byteLength.toString(),
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Expires": "0",
      },
    });
  } catch (fallbackErr: any) {
    console.error("PDF generation fallback also failed:", fallbackErr);
    return new NextResponse("Internal Server Error generating PDF", { status: 500 });
  }
}

export async function GET(request: NextRequest) {
  const searchParams = request.nextUrl.searchParams;
  let polygon: [number, number][] | null = null;
  const polyStr = searchParams.get("polygon");
  if (polyStr) {
    try {
      const parsed = JSON.parse(polyStr);
      if (Array.isArray(parsed) && parsed.length >= 3) {
        polygon = parsed;
      }
    } catch (_) {}
  }

  return handleSoilHealthCardPdfRequest(request, {
    fieldId: searchParams.get("fieldId") || "104",
    lang: searchParams.get("lang") || "en",
    token: searchParams.get("token") || "",
    farmerName: searchParams.get("farmer_name") || "",
    farmerId: searchParams.get("farmer_id") || "",
    polygon,
    plotName: searchParams.get("plot_name") || "",
  });
}

export async function POST(request: NextRequest) {
  let body: Record<string, any> = {};
  try {
    body = await request.json();
  } catch (_) {}

  const searchParams = request.nextUrl.searchParams;
  return handleSoilHealthCardPdfRequest(request, {
    fieldId: String(body.fieldId || searchParams.get("fieldId") || "104"),
    lang: String(body.lang || searchParams.get("lang") || "en"),
    token: String(body.token || searchParams.get("token") || ""),
    farmerName: body.farmer_name || searchParams.get("farmer_name") || "",
    farmerId: body.farmer_id || searchParams.get("farmer_id") || "",
    polygon: Array.isArray(body.polygon) ? body.polygon : null,
    plotName: body.plot_name || searchParams.get("plot_name") || "",
  });
}

