import Link from "next/link";
import { FilterButton, PageHeader, SearchField } from "@/components/ui";
import { issues } from "@/lib/product-data";

export default function IssuesPage() {
  return <div className="page-stack"><PageHeader title="Issues" description="Review validated failures across completed evaluations." actions={<div className="toolbar"><SearchField placeholder="Search issues"/><FilterButton>Severity</FilterButton><FilterButton>Category</FilterButton></div>}/><section className="panel issue-page-list">{issues.map((issue) => <article key={`${issue.category}-${issue.agent}`}><div><span className="issue-category">{issue.category}</span><span className={`severity ${issue.severity.toLowerCase()}`}>{issue.severity}</span></div><div><h2>{issue.scenario}</h2><p>{issue.evidence}</p><small>{issue.agent} · {issue.time}</small></div><Link className="button" href="/app/runs/RUN-1246">View Evidence</Link></article>)}</section></div>;
}
