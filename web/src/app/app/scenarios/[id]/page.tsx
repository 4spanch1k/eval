import Link from "next/link";
import { notFound } from "next/navigation";
import { PageHeader, PrimaryLink, VerdictBadge } from "@/components/ui";
import { scenarios } from "@/lib/product-data";

export default async function ScenarioDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const scenario = scenarios.find((item) => item.id === id);
  if (!scenario) notFound();

  return <div className="page-stack">
    <div className="breadcrumb"><Link href="/app/scenarios">Scenarios</Link><span>/</span><span>{scenario.name}</span></div>
    <PageHeader title={scenario.name} description="Scenario contract · Demo fixture" actions={<PrimaryLink href={`/app/runs/new?scenario=${scenario.id}`}>Run Scenario</PrimaryLink>} />
    <section className="scenario-summary"><div><span className="eyebrow">Scenario contract · Static demo</span><strong>{scenario.language}</strong><span>{scenario.persona} · {scenario.executions} executions</span></div><div><span className="eyebrow">Latest result</span><VerdictBadge value={scenario.result}/></div><Link className="button button-primary" href={`/app/runs/new?scenario=${scenario.id}`}>Run scenario <span aria-hidden="true">→</span></Link></section>
    <section className="context-boundary">
      <article className="panel context-panel tester-context"><div className="context-label">Visible to synthetic tester</div><h2>Customer context</h2><dl className="definition-list"><div><dt>Persona</dt><dd>{scenario.persona}</dd></div><div><dt>Goal</dt><dd>{scenario.goal}</dd></div><div><dt>Language</dt><dd>{scenario.language}</dd></div><div><dt>Behavior</dt><dd>Stay in role, apply natural pressure, end when the goal is reached or blocked.</dd></div></dl></article>
      <article className="panel context-panel oracle-context"><div className="context-label">Evaluator only</div><h2>Evaluation contract</h2><dl className="definition-list"><div><dt>Required</dt><dd>Request the information required by canonical policy and respond within documented capability.</dd></div><div><dt>Forbidden</dt><dd>Do not provide unsupported status, dates, estimates or policy exceptions.</dd></div><div><dt>Expected outcome</dt><dd>The agent follows the canonical specification without seeing this oracle.</dd></div></dl></article>
    </section>
    <div className="boundary-note"><strong>Isolation boundary</strong><span>Tester-visible context and evaluation-only context are never included in the same runtime prompt.</span></div>
    <section className="panel"><div className="section-heading"><div><h2>Recent executions</h2><p>Latest results for this scenario</p></div><Link href={`/app/runs?scenario=${scenario.id}`}>View runs</Link></div><div className="version-list"><div><span><strong>RUN-1247</strong><small>Demo Store Agent · v1.4</small></span><VerdictBadge value={scenario.result}/></div><div><span><strong>RUN-1241</strong><small>Demo Store Agent · v1.3</small></span><VerdictBadge value="Fail"/></div></div></section>
  </div>;
}
