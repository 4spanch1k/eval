import Link from "next/link";
import type { ReactNode } from "react";
import type { RunStatus, Verdict } from "@/lib/product-data";

export function PageHeader({ title, description, actions }: { title: string; description: string; actions?: ReactNode }) {
  return <header className="page-header"><div><h1>{title}</h1><p>{description}</p></div>{actions ? <div className="page-actions">{actions}</div> : null}</header>;
}

export function PrimaryLink({ href, children }: { href: string; children: ReactNode }) {
  return <Link className="button button-primary" href={href}>{children}</Link>;
}

export function MetricCard({ label, value, delta, tone = "neutral", detail = "vs last week" }: { label: string; value: string; delta?: string; tone?: string; detail?: string }) {
  const direction = delta?.trim().startsWith("-") ? "↓" : "↑";
  return <article className="metric-card"><p>{label}</p><strong>{value}</strong>{delta ? <div className={`metric-delta ${tone}`}><span>{direction} {delta}</span><small>{detail}</small></div> : null}</article>;
}

export function VerdictBadge({ value }: { value: Verdict }) {
  return <span className={`badge verdict-${value.toLowerCase()}`}><i />{value}</span>;
}

export function StatusBadge({ value }: { value: RunStatus }) {
  return <span className={`badge status-${value.toLowerCase()}`}><i />{value}</span>;
}

export function FilterButton({ children }: { children: ReactNode }) {
  return <button className="filter-button" type="button">{children}<span aria-hidden="true">⌄</span></button>;
}

export function SearchField({ placeholder }: { placeholder: string }) {
  return <label className="search-field"><span aria-hidden="true">⌕</span><input aria-label={placeholder} placeholder={placeholder} /></label>;
}
