import { managedAuth } from "../../../auth-server";

export const dynamic = "force-dynamic";

const getRoutes = /^(?:get-session|verify-email|reset-password(?:\/[A-Za-z0-9_-]+)?)$/;
const postRoutes = /^(?:sign-up\/email|sign-in\/email|sign-out|request-password-reset|reset-password|send-verification-email)$/;
const noStore = { "Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer" };

async function handle(request: Request, context: { params: Promise<{ path: string[] }> }) {
  const post = request.method === "POST";
  const { path } = await context.params;
  if (!(post ? postRoutes : getRoutes).test(path.join("/"))) {
    return new Response(null, { status: 404, headers: noStore });
  }
  if (post) {
    const onDeployment = process.env.VERCEL === "1" && process.env.VERCEL_ENV !== "development";
    const host = request.headers.get("host");
    const scheme = onDeployment ? "https:" : new URL(request.url).protocol;
    if (!host || request.headers.get("origin") !== `${scheme}//${host}`) {
      return Response.json({ message: "Use the same-origin account page." }, { status: 403, headers: noStore });
    }
  }
  try {
    const handler = managedAuth().handler();
    const response = await handler[post ? "POST" : "GET"](request, context);
    for (const [name, value] of Object.entries(noStore)) response.headers.set(name, value);
    return response;
  } catch {
    return Response.json({ message: "Account service temporarily unavailable." }, { status: 503, headers: noStore });
  }
}

export const GET = handle;
export const POST = handle;
