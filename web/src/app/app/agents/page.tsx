import Link from "next/link";
import { FilterButton, MetricCard, PageHeader, PrimaryLink, SearchField } from "@/components/ui";
import { agents } from "@/lib/product-data";

export default function AgentsPage() {
  return <div className="page-stack">
    <PageHeader title="Agents" description="Manage and monitor your AI agents." actions={<div className="toolbar"><SearchField placeholder="Search agents"/><FilterButton>Language</FilterButton><FilterButton>Version</FilterButton><FilterButton>Result</FilterButton><PrimaryLink href="/app/agents/new">＋ Add Agent</PrimaryLink></div>} />
    <section className="metric-grid four"><MetricCard label="Total Agents" value="12" delta="+2" detail="vs last month" tone="positive"/><MetricCard label="Agents Tested" value="8" delta="0%" detail="stable" tone="positive"/><MetricCard label="Average Pass Rate" value="92.4%" delta="+1.8%" detail="vs last month" tone="positive"/><MetricCard label="Agents With Regressions" value="2" delta="+1" detail="vs last month" tone="negative"/></section>
    <section className="panel"><div className="section-heading"><div><h2>Agent inventory</h2><p>Open an agent to review configuration, versions, runs and issues</p></div></div><div className="table-scroll"><table><thead><tr><th>Agent</th><th>Version</th><th>Languages</th><th>Last Run</th><th>Pass Rate</th><th>Open Issues</th><th>Trend</th><th>Actions</th></tr></thead><tbody>{agents.map((agent) => <tr key={agent.name}><td><Link className="table-link table-link-strong" href={`/app/agents/${agent.id}`}>{agent.name}</Link></td><td>{agent.version}</td><td>{agent.languages.join(", ")}</td><td>{agent.lastRun}</td><td><div className="rate-cell"><span><i style={{ width: `${agent.passRate}%` }}/></span><strong>{agent.passRate}%</strong></div></td><td><Link className="quiet-link" href={`/app/issues?agent=${agent.id}`}>{agent.issues}</Link></td><td className={`trend ${agent.trend.toLowerCase()}`}>{agent.trend}</td><td><Link className="table-link" href={`/app/runs/new?agent=${agent.id}`}>Run Test</Link></td></tr>)}</tbody></table></div></section>
  </div>;
}
