import Link from "next/link";
import { MetricCard, PageHeader, VerdictBadge } from "@/components/ui";

export default function RegressionsPage() {
  return <div className="page-stack"><PageHeader title="Regressions" description="Static comparison examples for previously passing behavior." actions={<Link className="button" href="/app/runs/new">Open run setup</Link>}/>
    <section className="metric-grid four"><MetricCard label="Active Regressions" value="3"/><MetricCard label="New This Week" value="1"/><MetricCard label="Resolved" value="8"/><MetricCard label="Affected Agents" value="2"/></section>
    <section className="panel"><div className="section-heading"><div><h2>Version comparisons</h2><p>Open a comparison to inspect the runs and exact evidence</p></div></div><div className="comparison-list"><Link href="/app/runs/RUN-1241"><span><strong>Demo Store Agent</strong><small>v1.3 → v1.4 · RU to KZ Language Switch</small></span><span className="comparison-verdicts"><VerdictBadge value="Pass"/><b>→</b><VerdictBadge value="Fail"/></span><em>New regression</em></Link><Link href="/app/runs/RUN-1246"><span><strong>Support Bot</strong><small>v2.0 → v2.1 · Order Status Without Number</small></span><span className="comparison-verdicts"><VerdictBadge value="Pass"/><b>→</b><VerdictBadge value="Fail"/></span><em>Open</em></Link></div></section>
  </div>;
}
