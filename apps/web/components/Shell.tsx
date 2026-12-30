"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { clearTokens, getToken } from "@/lib/api";

const NAV = [
  { href: "/dashboard", label: "Overview" },
  { href: "/inbox", label: "Inbox" },
  { href: "/tickets", label: "Tickets" },
  { href: "/agents", label: "AI Agents" },
  { href: "/knowledge", label: "Knowledge" },
  { href: "/channels", label: "Channels" },
  { href: "/integrations", label: "Integrations" },
  { href: "/evaluation", label: "Evaluation" },
  { href: "/audit", label: "Audit Logs" },
  { href: "/settings", label: "Settings" },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    setChecked(true);
    if (!getToken() && pathname !== "/login") {
      router.replace("/login");
    }
  }, [pathname, router]);

  if (pathname === "/login") {
    return <>{children}</>;
  }
  if (!checked) {
    return <div style={{ padding: 40 }}>Loading…</div>;
  }
  if (!getToken()) {
    return <div style={{ padding: 40 }}>Redirecting to login…</div>;
  }

  return (
    <div className="layout">
      <aside className="sidebar">
        <h1>Support Platform</h1>
        <p className="sub">Trustworthy AI Resolution</p>
        {NAV.map((n) => (
          <Link key={n.href} href={n.href} className={`navlink${pathname?.startsWith(n.href) ? " active" : ""}`}>
            {n.label}
          </Link>
        ))}
        <button
          className="secondary"
          style={{ marginTop: 18 }}
          onClick={() => { clearTokens(); router.replace("/login"); }}
        >
          Sign out
        </button>
      </aside>
      <main className="main">{children}</main>
    </div>
  );
}
