import type { NextRequest } from "next/server";

const LOCAL_BRIDGE = process.env.MP4MTV_BRIDGE_URL || "http://127.0.0.1:8788";

type RouteContext = { params: Promise<{ path: string[] }> | { path: string[] } };

async function proxy(request: NextRequest, context: RouteContext) {
  const params = await context.params;
  const path = params.path.map(encodeURIComponent).join("/");
  const incoming = new URL(request.url);
  const target = `${LOCAL_BRIDGE}/${path}${incoming.search}`;
  const headers = new Headers();
  const origin = request.headers.get("origin");
  if (origin) headers.set("origin", origin);
  const range = request.headers.get("range");
  if (range) headers.set("range", range);
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);

  try {
    const body = request.method === "GET" || request.method === "HEAD"
      ? undefined
      : await request.arrayBuffer();
    if (body) headers.set("content-length", String(body.byteLength));
    const init: RequestInit & { duplex?: "half" } = {
      method: request.method,
      headers,
      body,
      cache: "no-store",
    };
    const upstream = await fetch(target, init);
    const responseHeaders = new Headers();
    for (const name of ["content-type", "content-disposition", "content-length", "content-range", "accept-ranges"]) {
      const value = upstream.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    return new Response(upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: responseHeaders,
    });
  } catch (error) {
    return Response.json(
      { error: error instanceof Error ? error.message : "Local MP4MTV bridge is unavailable." },
      { status: 502 },
    );
  }
}

export const dynamic = "force-dynamic";
export const runtime = "nodejs";
export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const DELETE = proxy;
