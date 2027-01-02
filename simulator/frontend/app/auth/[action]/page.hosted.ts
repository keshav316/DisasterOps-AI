import { createElement } from "react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { AuthForm, type AuthAction } from "../../auth-form";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { referrer: "no-referrer", robots: { index: false, follow: false } };
const supported = new Set(["sign-in", "sign-up", "forgot-password", "reset-password", "verify-email"]);

export default async function AccountPage({ params, searchParams }: {
  params: Promise<{ action: string }>;
  searchParams: Promise<{ token?: string | string[]; reset?: string | string[] }>;
}) {
  const { action } = await params;
  if (!supported.has(action)) notFound();
  const { token, reset } = await searchParams;
  return createElement(AuthForm, {
    key: action,
    action: action as AuthAction,
    token: action === "reset-password" && typeof token === "string" && /^[A-Za-z0-9_-]{1,256}$/.test(token) ? token : undefined,
    passwordReset: action === "sign-in" && reset === "complete",
  });
}
