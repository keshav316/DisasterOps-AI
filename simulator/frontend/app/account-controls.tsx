"use client";

import { useState } from "react";
import { authClient } from "./auth-client";

export function AccountControls() {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function signOut() {
    setBusy(true);
    setFailed(false);
    try {
      const { error } = await authClient.signOut();
      if (error) throw error;
      window.location.assign("/");
    } catch {
      setFailed(true);
      setBusy(false);
    }
  }

  return <div className="accountControls">
    <span className="modeLabel">Hosted simulator</span>
    <button className="secondary" type="button" onClick={signOut} disabled={busy}>Sign out</button>
    {failed && <span className="accountError" role="alert">Could not sign out. Try again.</span>}
  </div>;
}
