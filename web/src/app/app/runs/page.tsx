import Link from "next/link";
import { AgentOrb } from "@/components/agent-orb";
import { FilterButton, PageHeader, PrimaryLink, StatusBadge, VerdictBadge } from "@/components/ui";
import { runs } from "@/lib/product-data";

export default function TestRunsPage() {
  return <div className="page-stack">
    <PageHeader title="Test Runs" description="Review completed evaluations and open the evidence behind each result." actions={<PrimaryLink href="/app/runs/new">Evaluate a call</PrimaryLink>} />
    <section className="run-source-callout"><div><span className="eyebrow">Live evaluator</span><h2>Inspect a real Eval API run</h2><p>This result comes from <code>eval_core</code> through the local API. It is read-only and not persisted.</p></div><Link className="button" href="/app/runs/demo">Open API result <span aria-hidden="true">→</span></Link></section>
    <div className="filter-row"><FilterButton>▣ &nbsp; Date range</FilterButton><FilterButton>Agent</FilterButton><FilterButton>Scenario</FilterButton><FilterButton>Verdict</FilterButton><FilterButton>Status</FilterButton><button className="clear-button" disabled title="Filtering requires API data" type="button">Clear filters</button></div>
    <section className="plain-section runs-table-panel"><div className="section-heading"><div><span className="eyebrow">History</span><h2>All Test Runs</h2><p>Static demo records are labelled until persistence is connected.</p></div><span className="quiet-meta">10 demo runs</span></div><div className="table-scroll"><table><thead><tr><th>Run ID</th><th>Agent</th><th>Version</th><th>Scenarios</th><th>Convos</th><th>Verdict</th><th>Status</th><th>Duration</th><th>Started</th></tr></thead><tbody>{runs.map((run) => <tr key={run.id}><td><Link className="table-link" href={`/app/runs/${run.id}`}>{run.id}</Link></td><td><div className="agent-cell"><AgentOrb agentId={run.agent.toLowerCase().replaceAll(" ", "-")}/><span className="cell-strong">{run.agent}</span></div></td><td>{run.version}</td><td>{run.scenarios}</td><td>{run.conversations}</td><td><VerdictBadge value={run.verdict}/></td><td><StatusBadge value={run.status}/></td><td>{run.duration}</td><td>{run.started}</td></tr>)}</tbody></table></div><footer className="table-footer"><span>Showing 10 demo runs</span><div><button disabled type="button">Previous</button><button disabled title="Pagination requires API data" type="button">Next · Requires API</button></div></footer></section>
  </div>;
}
