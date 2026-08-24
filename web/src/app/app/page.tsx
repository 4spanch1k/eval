import Link from "next/link";
import { PageHeader, MetricCard, PrimaryLink, StatusBadge, VerdictBadge } from "@/components/ui";
import { agents, issueBreakdown, issues, metrics, runs, scenarios } from "@/lib/product-data";

export default function OverviewPage() {
  return <div className="page-stack">
    <PageHeader title="Overview" description="Monitor the reliability of your AI agents." actions={<><button className="button" type="button">Last 7 days</button><PrimaryLink href="/app/runs/new">＋ New Test Run</PrimaryLink></>} />

    <section className="metric-grid five" aria-label="Reliability summary">
      {metrics.map((metric) => <MetricCard key={metric.label} {...metric} />)}
    </section>

    <section className="overview-chart-grid">
      <article className="panel trend-panel">
        <div className="section-heading"><div><h2>Pass Rate Over Time</h2><p>Reliability trends across recent test runs</p></div><span className="chart-value">94.2%</span></div>
        <div className="line-chart" aria-label="Pass rate line chart">
          <svg viewBox="0 0 720 220" role="img"><defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2563eb" stopOpacity=".18"/><stop offset="1" stopColor="#2563eb" stopOpacity="0"/></linearGradient></defs><path className="grid-line" d="M0 35H720M0 95H720M0 155H720M0 215H720"/><path className="area" d="M0 173 C70 160 98 176 145 142 S232 118 285 127 S374 80 430 101 S520 65 575 73 S652 38 720 48 L720 220 L0 220Z"/><path className="trend-line" d="M0 173 C70 160 98 176 145 142 S232 118 285 127 S374 80 430 101 S520 65 575 73 S652 38 720 48"/></svg>
          <div className="chart-axis"><span>Aug 18</span><span>Aug 19</span><span>Aug 20</span><span>Aug 21</span><span>Aug 22</span><span>Aug 23</span><span>Aug 24</span></div>
        </div>
      </article>
      <article className="panel outcome-panel"><h2>Test Outcomes</h2><div className="donut" aria-label="87 percent pass, 8 percent fail, 5 percent inconclusive"><span>1,247<small>runs</small></span></div><div className="legend"><p><i className="pass"/>Pass <strong>87%</strong></p><p><i className="fail"/>Fail <strong>8%</strong></p><p><i className="inconclusive"/>Inconclusive <strong>5%</strong></p></div></article>
    </section>

    <section className="panel"><div className="section-heading"><div><h2>Issues by Category</h2><p>Validated issues found across completed conversations</p></div><Link href="/app/issues">View all issues</Link></div><div className="bar-chart">{issueBreakdown.map((item) => <div className="bar-row" key={item.label}><span>{item.label}</span><div><i style={{ width: `${(item.value / 28) * 100}%` }}/></div><strong>{item.value}</strong></div>)}</div></section>

    <section className="panel"><div className="section-heading"><div><h2>Reliability by Agent</h2><p>Performance across active agent versions</p></div><Link href="/app/agents">All agents</Link></div><div className="table-scroll"><table><thead><tr><th>Agent</th><th>Version</th><th>Pass Rate</th><th>Total Runs</th><th>Issues</th><th>Trend</th></tr></thead><tbody>{agents.slice(0, 4).map((agent, index) => <tr key={agent.name}><td className="cell-strong">{agent.name}</td><td>{agent.version}</td><td><div className="rate-cell"><span><i style={{ width: `${agent.passRate}%` }}/></span><strong>{agent.passRate}%</strong></div></td><td>{[412,356,289,190][index]}</td><td>{agent.issues}</td><td className={`trend ${agent.trend.toLowerCase()}`}>{agent.trend === "Up" ? "↑" : agent.trend === "Down" ? "↓" : "•"} {agent.trend}</td></tr>)}</tbody></table></div></section>

    <section className="panel"><div className="section-heading"><div><h2>Scenario Performance</h2><p>Which scenarios fail most often</p></div><Link href="/app/scenarios">All scenarios</Link></div><div className="table-scroll"><table><thead><tr><th>Scenario</th><th>Executions</th><th>Pass Rate</th><th>Fail Rate</th><th>Avg Turns</th><th>Last Result</th></tr></thead><tbody>{scenarios.slice(0, 5).map((scenario, index) => <tr key={scenario.name}><td className="cell-strong">{scenario.name}</td><td>{scenario.executions}</td><td>{scenario.passRate}%</td><td>{(100 - scenario.passRate).toFixed(1)}%</td><td>{[4.8,5.8,6.2,7.1,8.4][index]}</td><td><VerdictBadge value={scenario.result}/></td></tr>)}</tbody></table></div></section>

    <section className="panel"><div className="section-heading"><div><h2>Recent Test Runs</h2><p>Latest executions across your workspace</p></div><Link href="/app/runs">All test runs</Link></div><div className="table-scroll"><table><thead><tr><th>Run ID</th><th>Agent</th><th>Version</th><th>Scenarios</th><th>Convos</th><th>Verdict</th><th>Status</th><th>Started</th></tr></thead><tbody>{runs.slice(0, 5).map((run) => <tr key={run.id}><td><Link className="table-link" href={`/app/runs/${run.id}`}>{run.id}</Link></td><td className="cell-strong">{run.agent}</td><td>{run.version}</td><td>{run.scenarios}</td><td>{run.conversations}</td><td><VerdictBadge value={run.verdict}/></td><td><StatusBadge value={run.status}/></td><td>{run.started.split(" ").slice(0, 3).join(" ")}</td></tr>)}</tbody></table></div></section>

    <section className="panel"><div className="section-heading"><div><h2>Active Issues</h2><p>Failures that need attention</p></div><Link href="/app/issues">View all issues</Link></div><div className="issue-list">{issues.map((issue) => <article key={`${issue.category}-${issue.agent}`}><div className="issue-tags"><span>{issue.category}</span><b>{issue.severity}</b></div><strong>{issue.agent}</strong><div><span>{issue.scenario}</span><p>{issue.evidence}</p></div><time>{issue.time}</time><Link href="/app/runs/RUN-1246">View Evidence</Link></article>)}</div></section>
  </div>;
}
