import Link from "next/link";
import { FilterButton, MetricCard, PageHeader, PrimaryLink, StatusBadge, VerdictBadge } from "@/components/ui";
import { runs } from "@/lib/product-data";

export default function TestRunsPage() {
  return <div className="page-stack">
    <PageHeader title="Test Runs" description="View and manage all test executions." actions={<PrimaryLink href="/app/runs/new">Evaluate Vapi call</PrimaryLink>} />
    <section className="panel api-run-discovery"><div className="section-heading"><div><h2>API-backed development run</h2><p>Inspect one real eval_core result served by the local Python API</p></div><span className="demo-state">Local API</span></div><div className="run-list"><Link href="/app/runs/demo"><span><strong>Demo API Run</strong><small>Real evaluator output · read only</small></span><span>Run detail, issues and evidence</span><VerdictBadge value="Fail"/><b aria-hidden="true">→</b></Link></div></section>
    <div className="filter-row"><FilterButton>▣ &nbsp; Date range</FilterButton><FilterButton>Agent</FilterButton><FilterButton>Scenario</FilterButton><FilterButton>Verdict</FilterButton><FilterButton>Status</FilterButton><button className="clear-button" disabled title="Filtering requires API data" type="button">Clear filters</button></div>
    <section className="metric-grid four"><MetricCard label="Total Runs" value="1,247" delta="+8.2%"/><MetricCard label="Pass Rate" value="94.2%" delta="+2.1%"/><MetricCard label="Failed Runs" value="47" delta="-5"/><MetricCard label="Incomplete Runs" value="12" delta="-4"/></section>
    <section className="panel"><div className="section-heading"><div><h2>All Test Runs</h2><p>10 static demo executions</p></div></div><div className="table-scroll"><table><thead><tr><th>Run ID</th><th>Agent</th><th>Version</th><th>Scenarios</th><th>Convos</th><th>Verdict</th><th>Status</th><th>Duration</th><th>Started</th></tr></thead><tbody>{runs.map((run) => <tr key={run.id}><td><Link className="table-link" href={`/app/runs/${run.id}`}>{run.id}</Link></td><td className="cell-strong">{run.agent}</td><td>{run.version}</td><td>{run.scenarios}</td><td>{run.conversations}</td><td><VerdictBadge value={run.verdict}/></td><td><StatusBadge value={run.status}/></td><td>{run.duration}</td><td>{run.started}</td></tr>)}</tbody></table></div><footer className="table-footer"><span>Showing 10 demo runs</span><div><button disabled type="button">Previous</button><button disabled title="Pagination requires API data" type="button">Next · Requires API</button></div></footer></section>
  </div>;
}
