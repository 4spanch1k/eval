import Link from "next/link";
import type { ReactNode } from "react";
import { Icon, type IconName } from "@/components/icons";
import type { RunStatus, Verdict } from "@/lib/product-data";

export function PageHeader({ title, description, actions }: { title: string; description: string; actions?: ReactNode }) {
  return <header className="page-header"><div><h1>{title}</h1><p>{description}</p></div>{actions ? <div className="page-actions">{actions}</div> : null}</header>;
}

export function PrimaryLink({ href, children }: { href: string; children: ReactNode }) {
  return <Link className="button button-primary" href={href}>{children}</Link>;
}

export function MetricCard({ label, value, delta, tone = "neutral", detail = "vs last week", href, icon, verdict }: { label: string; value?: string; delta?: string; tone?: string; detail?: string; href?: string; icon?: IconName; verdict?: Verdict }) {
  const direction = delta?.trim().startsWith("-") ? "↓" : "↑";
  const content = <><div className="metric-card-top"><p>{label}</p>{icon ? <span className={`metric-icon metric-icon-${icon}`}><Icon name={icon}/></span> : null}</div><strong>{verdict ? <VerdictBadge value={verdict}/> : value}</strong>{delta ? <div className={`metric-delta ${tone}`}><span>{direction} {delta}</span><small>{detail}</small></div> : null}{href ? <small className="metric-open">Open details →</small> : null}</>;
  return href ? <Link className="metric-card metric-card-link" href={href}>{content}</Link> : <article className="metric-card">{content}</article>;
}

export function VerdictBadge({ value }: { value: Verdict }) {
  const icon = value === "Pass" ? "check" : value === "Fail" ? "fail" : "minus";
  return <span aria-label={value} className={`badge verdict-badge verdict-${value.toLowerCase()}`} title={value}><Icon name={icon}/><span>{value}</span></span>;
}

export function StatusBadge({ value }: { value: RunStatus }) {
  return <span className={`badge status-${value.toLowerCase()}`}><i />{value}</span>;
}

export function FilterButton({ children }: { children: ReactNode }) {
  return <button className="filter-button" disabled title="Filtering requires API data" type="button">{children}<span aria-hidden="true">⌄</span></button>;
}

export function SearchField({ placeholder }: { placeholder: string }) {
  return <label className="search-field"><span aria-hidden="true">⌕</span><input aria-label={`${placeholder} — requires API`} disabled placeholder={`${placeholder} · Requires API`} /></label>;
}
