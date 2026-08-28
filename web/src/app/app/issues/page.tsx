import Link from "next/link";
import { FilterButton, PageHeader, SearchField } from "@/components/ui";
import { issues } from "@/lib/product-data";

export default function IssuesPage() {
  return <div className="page-stack"><PageHeader title="Issues" description="Start with evidence-backed failures that can block a release." actions={<div className="toolbar"><SearchField placeholder="Search issues"/><FilterButton>Severity</FilterButton><FilterButton>Category</FilterButton></div>}/><section className="issue-queue-intro"><span className="eyebrow">Review queue</span><strong>4 validated findings</strong><p>Each issue links to the exact conversation turn and violated expectation.</p></section><section className="plain-section issue-page-list">{issues.map((issue) => <article key={`${issue.category}-${issue.agent}`}><div className="issue-queue-leading"><span className={`severity-mark ${issue.severity.toLowerCase()}`} aria-hidden="true"/><div><span className="issue-category">{issue.category}</span><span className={`severity ${issue.severity.toLowerCase()}`}>{issue.severity}</span></div></div><div><h2>{issue.scenario}</h2><p>{issue.evidence}</p><small>{issue.agent} · {issue.time}</small></div><Link className="button" href="/app/runs/RUN-1246">View evidence <span aria-hidden="true">→</span></Link></article>)}</section></div>;
}
