import Link from "next/link";
import { PageHeader, MetricCard, PrimaryLink, StatusBadge, VerdictBadge } from "@/components/ui";
import { issueBreakdown, issues, metrics, runs } from "@/lib/product-data";

export default function OverviewPage() {
  return <div className="page-stack overview-page">
    <PageHeader title="Overview" description="Reliability signals from the last 7 days." actions={<><button className="button" disabled title="Date filtering requires API data" type="button">Last 7 days · Demo</button><PrimaryLink href="/app/runs/new">＋ New Test Run</PrimaryLink></>} />

    <section className="metric-grid five" aria-label="Reliability summary">
      {metrics.map((metric) => <MetricCard key={metric.label} {...metric} />)}
    </section>

    <section className="overview-primary-grid">
      <article className="panel attention-panel">
        <div className="section-heading"><div><h2>Needs attention</h2><p>Validated failures and regressions ordered by impact</p></div><Link href="/app/issues">View all</Link></div>
        <div className="attention-list">
          {issues.slice(0, 3).map((issue, index) => <Link href={`/app/runs/${index === 0 ? "RUN-1244" : "RUN-1246"}#evidence`} key={`${issue.category}-${issue.scenario}`}>
            <span className={`attention-index ${issue.severity.toLowerCase()}`}>{String(index + 1).padStart(2, "0")}</span>
            <span><strong>{issue.scenario}</strong><small>{issue.category} · {issue.agent}</small></span>
            <span className="attention-action">Inspect evidence →</span>
          </Link>)}
        </div>
      </article>

      <article className="panel trend-panel">
        <div className="section-heading"><div><h2>Pass rate</h2><p>Across completed conversations</p></div><Link href="/app/analytics">Open analytics</Link></div>
        <div className="trend-summary"><strong>94.2%</strong><span>+2.1% from previous period</span></div>
        <div className="line-chart" aria-label="Pass rate increased from 89 to 94.2 percent over seven days">
          <svg viewBox="0 0 720 220" role="img"><defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2563eb" stopOpacity=".12"/><stop offset="1" stopColor="#2563eb" stopOpacity="0"/></linearGradient></defs><path className="grid-line" d="M0 35H720M0 95H720M0 155H720M0 215H720"/><path className="area" d="M0 173 C70 160 98 176 145 142 S232 118 285 127 S374 80 430 101 S520 65 575 73 S652 38 720 48 L720 220 L0 220Z"/><path className="trend-line" d="M0 173 C70 160 98 176 145 142 S232 118 285 127 S374 80 430 101 S520 65 575 73 S652 38 720 48"/></svg>
          <div className="chart-axis"><span>Aug 18</span><span>Aug 20</span><span>Aug 22</span><span>Aug 24</span></div>
        </div>
      </article>
    </section>

    <section className="overview-secondary-grid">
      <article className="panel">
        <div className="section-heading"><div><h2>Recent runs</h2><p>Open a run to inspect conversations and provider calls</p></div><Link href="/app/runs">All runs</Link></div>
        <div className="run-list">{runs.slice(0, 5).map((run) => <Link href={`/app/runs/${run.id}`} key={run.id}><span><strong>{run.id}</strong><small>{run.agent} · {run.version}</small></span><span>{run.conversations} conversations</span><VerdictBadge value={run.verdict}/><StatusBadge value={run.status}/><b aria-hidden="true">→</b></Link>)}</div>
      </article>

      <article className="panel">
        <div className="section-heading"><div><h2>Issue distribution</h2><p>Validated issues in this period</p></div><Link href="/app/issues">Open issues</Link></div>
        <div className="bar-chart">{issueBreakdown.map((item) => <Link className="bar-row" href={`/app/issues?category=${encodeURIComponent(item.label)}`} key={item.label}><span>{item.label}</span><div><i style={{ width: `${(item.value / 28) * 100}%` }}/></div><strong>{item.value}</strong></Link>)}</div>
      </article>
    </section>
  </div>;
}
