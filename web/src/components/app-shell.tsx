"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Icon, type IconName } from "@/components/icons";

const navigation: Array<{ href: string; label: string; icon: IconName }> = [
  { href: "/app", label: "Overview", icon: "overview" },
  { href: "/app/runs", label: "Test Runs", icon: "runs" },
  { href: "/app/agents", label: "Agents", icon: "agents" },
  { href: "/app/scenarios", label: "Scenarios", icon: "scenarios" },
  { href: "/app/issues", label: "Issues", icon: "issues" },
  { href: "/app/regressions", label: "Regressions", icon: "regressions" },
  { href: "/app/analytics", label: "Analytics", icon: "analytics" },
  { href: "/app/benchmarks", label: "Benchmarks", icon: "benchmarks" },
];

function isActive(pathname: string, href: string) {
  return href === "/app" ? pathname === href : pathname.startsWith(href);
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  return <div className="app-shell">
    <aside className="app-sidebar">
      <Link className="app-brand" href="/app" aria-label="Eval overview"><span>E</span><strong>Eval</strong></Link>
      <nav aria-label="Product navigation">
        {navigation.map((item) => <Link aria-label={item.label} className={isActive(pathname, item.href) ? "active" : ""} href={item.href} key={item.href}><Icon name={item.icon}/><span>{item.label}</span></Link>)}
      </nav>
      <div className="sidebar-footer">
        <Link aria-label="Settings" href="/app/settings"><Icon name="settings"/><span>Settings</span></Link>
        <button disabled title="Requires authentication" type="button"><Icon name="logout"/>Log out</button>
      </div>
    </aside>
    <main className="app-main"><div className="workspace-strip" role="status"><strong>Demo workspace</strong><span>Static interface data · No API connected</span></div>{children}</main>
  </div>;
}
