import { createNeonAuth } from "@neon/auth/next/server";

export function managedAuth() {
  const baseUrl = process.env.NEON_AUTH_BASE_URL;
  const secret = process.env.NEON_AUTH_COOKIE_SECRET;
  if (!baseUrl || !secret || secret.length < 32) {
    throw new Error("Account service configuration is incomplete");
  }
  return createNeonAuth({ baseUrl, cookies: { secret }, logLevel: "silent" });
}

export async function verifiedOwner() {
  const { data, error } = await managedAuth().getSession({ query: { disableCookieCache: "true" } });
  if (error && error.status !== 401 && error.status !== 403) {
    throw new Error("Account service unavailable");
  }
  const user = data?.user;
  return user?.emailVerified && /^[A-Za-z0-9_-]{1,128}$/.test(user.id) ? user.id : null;
}
