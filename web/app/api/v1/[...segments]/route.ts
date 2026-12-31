import type { NextRequest } from "next/server";

type Route = { params: Promise<{ segments: string[] }> };

async function proxy(request: NextRequest, route: Route) {
  const { segments } = await route.params;
  if (segments.some(segment => !segment || segment === "." || segment === ".." || /[/\\]/.test(segment))) {
    return new Response(null, { status: 400 });
  }
  const backend = process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000";
  const path = segments.map(segment => encodeURIComponent(segment).replaceAll("%3A", ":")).join("/");
  const url = new URL("/v1/" + path + request.nextUrl.search, backend);
  const headers = new Headers();
  for (const name of ["cookie", "content-type", "origin", "accept", "authorization", "a2a-version", "x-homematch-account"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  try {
    const response = await fetch(url, {
      method: request.method,
      cache: "no-store",
      redirect: "error",
      headers,
      body: request.method === "GET" || request.method === "HEAD" ? undefined : await request.arrayBuffer(),
      signal: request.signal,
    });
    const downstream = new Headers();
    for (const name of ["content-type", "cache-control", "x-accel-buffering", "www-authenticate", "retry-after"]) {
      const value = response.headers.get(name);
      if (value) downstream.set(name, value);
    }
    for (const value of response.headers.getSetCookie()) downstream.append("set-cookie", value);
    return new Response(response.body, { status: response.status, headers: downstream });
  } catch {
    return Response.json({ status: "SERVICE_UNAVAILABLE", detail: "Kết nối với HomeMatch bị gián đoạn." },
                         { status: 503 });
  }
}

export { proxy as GET, proxy as POST, proxy as PATCH, proxy as DELETE };
