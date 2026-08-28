"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Icon, type IconName } from "@/components/icons";

const navigation: Array<{ href: string; label: string; icon: IconName }> = [
  { href: "/app", label: "Overview", icon: "overview" },
  { href: "/app/runs", label: "Test Runs", icon: "runs" },
  { href: "/app/agents", label: "Agents", icon: "agents" },
  { href: "/app/issues", label: "Issues", icon: "issues" },
  { href: "/app/regressions", label: "Regressions", icon: "regressions" },
];

function isActive(pathname: string, href: string) {
  return href === "/app" ? pathname === href : pathname.startsWith(href);
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  return <div className="app-shell">
    <aside className="app-sidebar">
      <Link className="app-brand" href="/app" aria-label="Eval overview"><span className="app-brand-mark">E</span><span className="app-brand-copy"><strong>Eval</strong><small>Reliability workspace</small></span></Link>
      <div className="sidebar-label">Workspace</div>
      <nav className="app-primary-nav" aria-label="Product navigation">
        {navigation.map((item) => <Link aria-label={item.label} className={isActive(pathname, item.href) ? "active" : ""} href={item.href} key={item.href}><Icon name={item.icon}/><span>{item.label}</span></Link>)}
      </nav>
      <div className="sidebar-label sidebar-label-secondary">Explore</div>
      <nav className="app-secondary-nav" aria-label="Additional navigation">
        <Link className={isActive(pathname, "/app/scenarios") ? "active" : ""} href="/app/scenarios"><Icon name="scenarios"/><span>Scenarios</span></Link>
        <Link className={isActive(pathname, "/app/benchmarks") ? "active" : ""} href="/app/benchmarks"><Icon name="benchmarks"/><span>Benchmarks</span></Link>
        <Link className={isActive(pathname, "/app/analytics") ? "active" : ""} href="/app/analytics"><Icon name="analytics"/><span>Analytics</span></Link>
      </nav>
      <div className="sidebar-footer">
        <Link aria-label="Settings" href="/app/settings"><Icon name="settings"/><span>Settings</span></Link>
        <button disabled title="Requires authentication" type="button"><Icon name="logout"/>Log out</button>
      </div>
    </aside>
    <main className="app-main">
      <header className="app-topbar"><div className="app-breadcrumb"><span className="app-breadcrumb-current">Demo workspace</span><span aria-hidden="true">/</span><span>Reliability</span></div><span className="environment-badge"><i/>Static preview</span></header>
      {children}
    </main>
  </div>;
}
