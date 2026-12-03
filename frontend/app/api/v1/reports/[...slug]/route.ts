import { NextRequest, NextResponse } from "next/server";

export const dynamic = "force-dynamic";

function resolveBackendUrl(): string {
  const raw =
    process.env.BACKEND_INTERNAL_URL ||
    process.env.BACKEND_URL ||
    (process.env.VERCEL_URL ? `https://${process.env.VERCEL_URL}` : "http://127.0.0.1:8000");
  if (raw.includes("your-backend-service") || raw.includes("example.com")) {
    return "http://127.0.0.1:8000";
  }
  if (!raw.startsWith("http://") && !raw.startsWith("https://")) {
    return `https://${raw}`;
  }
  return raw;
}

async function proxyReportsRequest(
  request: NextRequest,
  slug: string[],
  method: "GET" | "POST"
): Promise<NextResponse> {
  const slugPath = (slug || []).join("/");
  const queryString = request.nextUrl.searchParams.toString();
  const targetUrl = `${resolveBackendUrl()}/api/v1/reports/${slugPath}${queryString ? `?${queryString}` : ""}`;

  const headers: Record<string, string> = {};
  const authHeader = request.headers.get("authorization");
  if (authHeader) {
    headers["Authorization"] = authHeader;
  }

  let body: string | undefined;
  if (method === "POST") {
    headers["Content-Type"] = "application/json";
    try {
      const txt = await request.text();
      if (txt && txt.trim()) body = txt;
    } catch (_) {}
  }

  try {
    const backendRes = await fetch(targetUrl, {
      method,
      headers,
      body,
      cache: "no-store",
      signal: AbortSignal.timeout(30000),
    });

    const contentType = backendRes.headers.get("content-type") || "application/json";
    if (!backendRes.ok) {
      const errText = await backendRes.text();
      return new NextResponse(errText || "Backend error", {
        status: backendRes.status,
        headers: { "Content-Type": contentType },
      });
    }

    if (contentType.includes("application/pdf") || contentType.includes("image/")) {
      const buf = await backendRes.arrayBuffer();
      const respHeaders: Record<string, string> = {
        "Content-Type": contentType,
        "Cache-Control": backendRes.headers.get("cache-control") || "no-store",
      };
      const disp = backendRes.headers.get("content-disposition");
      if (disp) {
        respHeaders["Content-Disposition"] = disp;
      }
      return new NextResponse(buf, { status: 200, headers: respHeaders });
    }

    const data = await backendRes.json();
    return NextResponse.json(data, { status: 200 });
  } catch (err: any) {
    return NextResponse.json(
      { detail: err?.message || "Failed to reach backend reports service" },
      { status: 502 }
    );
  }
}

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ slug: string[] }> }
) {
  const { slug } = await params;
  return proxyReportsRequest(request, slug, "GET");
}

export async function POST(
  request: NextRequest,
  { params }: { params: Promise<{ slug: string[] }> }
) {
  const { slug } = await params;
  return proxyReportsRequest(request, slug, "POST");
}
