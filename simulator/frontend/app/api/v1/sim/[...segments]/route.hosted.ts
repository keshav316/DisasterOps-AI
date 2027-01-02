import { NextResponse } from "next/server";
import { verifiedOwner } from "../../../../auth-server";

export const dynamic = "force-dynamic";
export const maxDuration = 75;

const noStore = { "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff" };
const maxRequestBytes = 321 * 1024;
const uuid = "[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}";
const getRoutes = new RegExp(`^(?:schema|scenarios(?:/[a-z][a-z0-9_-]{0,63})?|scenarios/flood-v1/observations|versions(?:/${uuid})?|comparisons(?:/${uuid}(?:/exports/(?:csv|json|pdf))?)?)$`);
const postRoutes = /^(?:scenarios(?:\/validate)?|comparisons|runs)$/;

function error(status: number, detail: string) {
  return NextResponse.json({ detail }, { status, headers: noStore });
}

function upstreamOrigin(): URL | null {
  try {
    const url = new URL(process.env.SIM_API_INTERNAL_URL ?? "");
    if (url.username || url.password || url.pathname !== "/" || url.search || url.hash) return null;
    if (url.protocol === "https:" || url.protocol === "http:") return url;
  } catch {
    return null;
  }
  return null;
}

async function body(request: Request): Promise<Uint8Array<ArrayBuffer> | null> {
  if (!request.body) return new Uint8Array();
  const reader = request.body.getReader();
  const bytes = new Uint8Array(maxRequestBytes);
  let length = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return bytes.subarray(0, length);
      if (length + value.byteLength > maxRequestBytes) {
        await reader.cancel();
        return null;
      }
      bytes.set(value, length);
      length += value.byteLength;
    }
  } finally {
    reader.releaseLock();
  }
}

async function forward(request: Request, context: { params: Promise<{ segments: string[] }> }) {
  const { segments } = await context.params;
  const path = segments.join("/");
  const posting = request.method === "POST";
  if (!(posting ? postRoutes : getRoutes).test(path)) return error(404, "Unknown simulator route");
  if (posting) {
    const onDeployment = process.env.VERCEL === "1" && process.env.VERCEL_ENV !== "development";
    const scheme = onDeployment ? "https:" : new URL(request.url).protocol;
    const host = request.headers.get("host");
    if (!host || request.headers.get("origin") !== `${scheme}//${host}`) return error(403, "Use the same-origin simulator workbench");
    if (request.headers.get("content-type")?.split(";", 1)[0].trim().toLowerCase() !== "application/json") {
      return error(415, "Expected application/json");
    }
  }
  const owner = await verifiedOwner().catch(() => undefined);
  if (owner === undefined) return error(503, "Account service temporarily unavailable");
  if (!owner) return error(401, "Sign in with a verified email to continue");
  const origin = upstreamOrigin();
  const token = process.env.SIM_INTERNAL_TOKEN ?? "";
  if (!origin || origin.host === request.headers.get("host") || !/^[A-Za-z0-9_-]{43,128}$/.test(token)) {
    return error(503, "Private simulator configuration is incomplete");
  }
  const headers = new Headers({ Authorization: `Bearer ${token}`, "X-Simulator-Owner": owner });
  try {
    let payload: Uint8Array<ArrayBuffer> | undefined;
    if (posting) {
      const data = await body(request);
      if (!data) return error(413, "Hosted request exceeds the 321 KiB limit");
      payload = data;
      headers.set("Content-Type", "application/json");
      const key = request.headers.get("idempotency-key");
      if (key) headers.set("Idempotency-Key", key);
    }
    const response = await fetch(new URL(`/api/v1/sim/${path}`, origin), {
      method: request.method, headers, body: payload, redirect: "error",
      signal: AbortSignal.timeout(65_000), cache: "no-store",
    });
    const type = response.headers.get("content-type") ?? "";
    const mediaType = type.split(";", 1)[0];
    if (mediaType !== "application/json" && mediaType !== "text/csv" &&
      !(mediaType === "application/pdf" && path.endsWith("/exports/pdf"))) {
      await response.body?.cancel();
      return error(503, "The hosted simulator is waking up or temporarily unavailable. Try again shortly.");
    }
    const output = new Headers({ ...noStore, "Content-Type": type });
    const disposition = response.headers.get("content-disposition");
    if (disposition) output.set("Content-Disposition", disposition);
    return new Response(response.body, { status: response.status, headers: output });
  } catch {
    return error(503, "The hosted simulator is waking up or temporarily unavailable. Try again shortly.");
  }
}

export const GET = forward;
export const POST = forward;
