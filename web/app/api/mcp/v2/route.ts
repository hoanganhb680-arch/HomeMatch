import type { NextRequest } from "next/server";

async function proxyMcp(request: NextRequest) {
  const backend = process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000";
  const url = new URL("/mcp/v2/" + request.nextUrl.search, backend);
  const headers = new Headers();
  for (const name of [
    "authorization",
    "content-type",
    "accept",
    "origin",
    "mcp-session-id",
    "mcp-protocol-version",
  ]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  try {
    const response = await fetch(url, {
      method: request.method,
      cache: "no-store",
      redirect: "error",
      headers,
      body:
        request.method === "GET" || request.method === "HEAD"
          ? undefined
          : await request.arrayBuffer(),
      signal: request.signal,
    });
    const downstream = new Headers();
    for (const name of [
      "content-type",
      "www-authenticate",
      "cache-control",
      "mcp-session-id",
      "x-accel-buffering",
    ]) {
      const value = response.headers.get(name);
      if (value) downstream.set(name, value);
    }
    return new Response(response.body, { status: response.status, headers: downstream });
  } catch {
    return Response.json(
      { error: "service_unavailable", detail: "MCP v2 endpoint temporarily unreachable." },
      { status: 503 },
    );
  }
}

export { proxyMcp as GET, proxyMcp as POST, proxyMcp as DELETE };
