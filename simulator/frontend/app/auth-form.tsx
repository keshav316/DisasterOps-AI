"use client";

import type { FormEvent } from "react";
import { useState } from "react";
import { authClient } from "./auth-client";

export const actions = {
  "sign-in": { title: "Sign in", detail: "Open your private simulation workspace." },
  "sign-up": { title: "Create an account", detail: "Verify your email to start with your own workspace." },
  "forgot-password": { title: "Forgot password", detail: "Enter the email address for your account." },
  "reset-password": { title: "Set a new password", detail: "Choose a password with at least 10 characters." },
  "verify-email": { title: "Resend verification", detail: "Enter the email address you used to sign up." },
} as const;
export type AuthAction = keyof typeof actions;

type SignInResponse = { code?: unknown; user?: { emailVerified?: unknown } };

export function AuthForm({ action, token, passwordReset }: { action: AuthAction; token?: string; passwordReset?: boolean }) {
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [verificationRequired, setVerificationRequired] = useState(false);
  const { title, detail } = actions[action];
  const signup = action === "sign-up";
  const signin = action === "sign-in";
  const reset = action === "reset-password";
  const needsPassword = signup || signin || reset;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const email = String(fields.get("email") ?? "").trim();
    const password = String(fields.get("password") ?? "");
    if ((signup || reset) && password !== fields.get("confirmation")) {
      setNotice("");
      setError("Passwords must match.");
      return;
    }
    const callbackURL = new URL("/auth/sign-in", window.location.origin).href;
    setBusy(true);
    setError("");
    setNotice("");
    setVerificationRequired(false);
    try {
      if (signin) {
        const response = await fetch("/api/auth/sign-in/email", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password }),
        });
        const result: SignInResponse | null = await response.json().catch(() => null);
        if (response.ok && result?.user?.emailVerified === true) {
          window.location.assign("/workbench");
        } else if (
          (response.status === 403 && result?.code === "EMAIL_NOT_VERIFIED") ||
          (response.ok && result?.user?.emailVerified === false)
        ) {
          setVerificationRequired(true);
        } else {
          setError(response.status >= 500 ? "Account service temporarily unavailable." : "Sign-in failed. Check your email and password.");
        }
      } else if (signup) {
        const { error } = await authClient.signUp.email({
          name: String(fields.get("name") ?? "").trim(), email, password, callbackURL,
        });
        if (error && error.status >= 500) throw error;
        setNotice("If this email can be registered, a verification link will arrive shortly.");
      } else if (reset && token) {
        const { error } = await authClient.resetPassword({ token, newPassword: password });
        if (error) {
          setError("Could not reset your password. Request a new reset link and try again.");
        } else {
          window.location.replace("/auth/sign-in?reset=complete");
        }
      } else if (action === "forgot-password") {
        const redirectTo = new URL("/auth/reset-password", window.location.origin).href;
        const { error } = await authClient.requestPasswordReset({ email, redirectTo });
        if (error && error.status >= 500) throw error;
        setNotice("If an account exists for this email, a reset link will arrive shortly.");
      } else {
        const { error } = await authClient.sendVerificationEmail({ email, callbackURL });
        if (error && error.status >= 500) throw error;
        setNotice("If this account needs verification, a new link will arrive shortly.");
      }
    } catch {
      setError("Account service temporarily unavailable. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="accountPage">
      <a className="accountHome" href="/">DisasterOps AI</a>
      <section className="panel accountCard">
        <h1>{title}</h1>
        <p>{detail}</p>
        {passwordReset && <p role="status">Password updated. Sign in with your new password.</p>}
        {reset && !token ? (
          <p role="alert">This reset link is incomplete or expired. <a href="/auth/forgot-password">Request a new link.</a></p>
        ) : (
          <form className="accountForm" onSubmit={submit}>
            {signup && <label>Name<input name="name" autoComplete="name" required maxLength={80} /></label>}
            {!reset && <label>Email<input type="email" name="email" autoComplete="email" required maxLength={254} /></label>}
            {needsPassword && (
              <label>Password
                <input type="password" name="password" autoComplete={signin ? "current-password" : "new-password"} minLength={signin ? undefined : 10} maxLength={128} required />
              </label>
            )}
            {(signup || reset) && (
              <label>Confirm password
                <input type="password" name="confirmation" autoComplete="new-password" required minLength={10} maxLength={128} />
              </label>
            )}
            <button className="primary" type="submit" disabled={busy}>{busy ? "Please wait…" : title}</button>
            {notice && <p role="status">{notice}</p>}
            {error && <p className="accountError" role="alert">{error}</p>}
            {verificationRequired && (
              <p className="accountError" role="alert">
                Verify your email before signing in. <a href="/auth/verify-email">Resend verification link</a>
              </p>
            )}
          </form>
        )}
        <nav className="accountLinks" aria-label="Account options">
          {signin ? <>
            <a href="/auth/sign-up">Create an account</a>
            <a href="/auth/forgot-password">Forgot password?</a>
            {!verificationRequired && <a href="/auth/verify-email">Resend verification</a>}
          </> : <a href="/auth/sign-in">Back to sign in</a>}
        </nav>
      </section>
    </main>
  );
}
