import Link from "next/link";
import { notFound } from "next/navigation";
import { MetricCard, PageHeader, PrimaryLink, VerdictBadge } from "@/components/ui";
import { agents, runs } from "@/lib/product-data";

export default async function AgentDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const agent = agents.find((item) => item.id === id);
  if (!agent) notFound();
  const agentRuns = runs.filter((run) => run.agent === agent.name).slice(0, 4);

  return <div className="page-stack">
    <div className="breadcrumb"><Link href="/app/agents">Agents</Link><span>/</span><span>{agent.name}</span></div>
    <PageHeader title={agent.name} description={`${agent.version} · Tested ${agent.lastRun}`} actions={<PrimaryLink href={`/app/runs/new?agent=${agent.id}`}>Run Test</PrimaryLink>} />
    <section className="metric-grid four"><MetricCard label="Pass Rate" value={`${agent.passRate}%`} href={`/app/analytics?agent=${agent.id}`}/><MetricCard label="Open Issues" value={String(agent.issues)} href={`/app/issues?agent=${agent.id}`}/><MetricCard label="Languages" value={agent.languages.join(" · ")}/><MetricCard label="Current Version" value={agent.version}/></section>
    <section className="detail-grid">
      <article className="panel"><div className="section-heading"><div><h2>Implementation</h2><p>Static configuration preview for this agent version</p></div><button className="button" disabled title="Editing requires API and persistence" type="button">Edit version · Requires API</button></div><dl className="definition-list"><div><dt>Role</dt><dd>AI operator for an online store</dd></div><div><dt>Provider</dt><dd>DeepSeek · Demo configuration</dd></div><div><dt>Business rules</dt><dd>6 demo rules</dd></div><div><dt>Knowledge</dt><dd>Orders, delivery and return policy</dd></div><div><dt>Languages</dt><dd>{agent.languages.join(", ")}</dd></div></dl></article>
      <article className="panel"><div className="section-heading"><div><h2>Version history</h2><p>Reliability changes across agent releases</p></div></div><div className="version-list"><div><span><strong>{agent.version}</strong><small>Current · Aug 24</small></span><b>{agent.passRate}%</b></div><div><span><strong>v1.3</strong><small>Aug 21</small></span><b>88.9%</b></div><div><span><strong>v1.2</strong><small>Aug 12</small></span><b>91.4%</b></div></div></article>
    </section>
    <section className="panel"><div className="section-heading"><div><h2>Recent runs</h2><p>Open a run to inspect conversations and evidence</p></div><Link href={`/app/runs?agent=${agent.id}`}>All runs</Link></div><div className="run-list">{agentRuns.map((run) => <Link href={`/app/runs/${run.id}`} key={run.id}><span><strong>{run.id}</strong><small>{run.started}</small></span><span>{run.scenarios} scenarios</span><VerdictBadge value={run.verdict}/><b aria-hidden="true">→</b></Link>)}</div></section>
  </div>;
}
