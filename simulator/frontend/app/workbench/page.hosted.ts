import { createElement } from "react";
import { redirect } from "next/navigation";
import { verifiedOwner } from "../auth-server";
import Workbench from "../workbench";

export const dynamic = "force-dynamic";

export default async function AccountWorkbench() {
  const owner = await verifiedOwner().catch(() => undefined);
  if (owner === undefined) {
    return createElement("main", { className: "accountPage" },
      createElement("h1", null, "Account service temporarily unavailable"),
      createElement("a", { href: "/workbench" }, "Try again"));
  }
  if (!owner) redirect("/auth/sign-in");
  return createElement(Workbench);
}
