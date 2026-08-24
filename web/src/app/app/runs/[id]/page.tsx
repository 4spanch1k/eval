import Link from "next/link";
import { ApiRunDetail } from "@/components/api-run-detail";
import { MetricCard, PageHeader, VerdictBadge } from "@/components/ui";
import { fetchDemoRun } from "@/lib/eval-api";
import { conversationDetails, conversations } from "@/lib/product-data";

export default async function TestRunDetailPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ conversation?: string }> }) {
  const { id } = await params;
  const { conversation } = await searchParams;
  if (id === "demo") {
    const result = await fetchDemoRun();
    if (!result.ok) {
      return <ApiUnavailableState/>;
    }
    return <ApiRunDetail run={result.data} selectedConversationId={conversation}/>;
  }
  const selectedId = conversation ?? "CONV-02";
  const selectedConversation = conversations.find((item) => item.id === selectedId);
  const detail = conversationDetails[selectedId];

  return <div className="page-stack">
    <div className="breadcrumb"><Link href="/app/runs">Test Runs</Link><span>/</span><span>{id}</span></div>
    <PageHeader title={`Test Run ${id}`} description="Demo Store Agent · v1.4 · Static demo result" actions={<><Link className="button" href={`/app/regressions?run=${id}`}>View comparison demo</Link><Link className="button button-primary" href="/app/runs/new">Set up another run</Link></>}/>
    <section className="metric-grid four"><MetricCard label="Run Verdict" value="Fail" delta="3 issues" tone="negative" detail="demo result" href="#evidence"/><MetricCard label="Conversations" value="4" href="#conversations"/><MetricCard label="Passed" value="1 / 4"/><MetricCard label="Provider Calls" value="37" href="#provider-calls"/></section>

    <section className="run-workspace" id="conversations">
      <aside className="panel conversation-rail"><div className="section-heading"><div><h2>Conversations</h2><p>4 static fixtures in this demo run</p></div></div><nav aria-label="Run conversations">{conversations.map((item) => <Link className={item.id === selectedId ? "active" : ""} href={`/app/runs/${id}?conversation=${item.id}`} key={item.id}><span><strong>{item.scenario}</strong><small>{item.id} · {item.turns} turns · {item.calls} calls</small></span><VerdictBadge value={item.verdict}/></Link>)}</nav></aside>

      {selectedConversation && detail ? <>
        <article className="panel transcript-panel"><div className="section-heading"><div><h2>Conversation</h2><p>{selectedConversation.scenario} · {selectedConversation.language}</p></div><VerdictBadge value={selectedConversation.verdict}/></div><div className="transcript">
          {detail.messages.map((message, index) => <div className={message.evidence ? "evidence-turn" : ""} id={message.evidence ? `evidence-turn-${index}` : undefined} key={`${message.turn}-${message.speaker}-${index}`}><span>Turn {message.turn} · {message.speaker}</span><p>{message.text}</p>{message.evidence ? <small>Evidence</small> : null}</div>)}
        </div></article>

        <aside className="panel inspector" id="evidence"><div className="inspector-header"><span>Evaluation</span><VerdictBadge value={selectedConversation.verdict}/></div><section><label>Run status</label><strong>Completed · Demo</strong></section><section><label>Evaluation completeness</label><strong>{detail.evaluation.completeness}</strong></section><section><label>Summary</label><p>{detail.evaluation.summary}</p></section>{detail.evaluation.issue ? <section className="issue-detail"><div><span>{detail.evaluation.issue.category}</span><b>{detail.evaluation.issue.severity}</b></div><p>{detail.evaluation.issue.message}</p><a href={`#evidence-turn-${detail.messages.findIndex((message) => message.text === detail.evaluation.issue?.evidence)}`}><blockquote>“{detail.evaluation.issue.evidence}”</blockquote></a><small>Turn {detail.evaluation.issue.turn} · Agent · {detail.evaluation.issue.confidence}% confidence</small></section> : <div className="evaluation-empty"><strong>No issues in this demo fixture</strong><span>All evaluated criteria passed.</span></div>}<details open id="provider-calls"><summary>Criterion and call details</summary><dl><div><dt>Criterion kind</dt><dd>{detail.evaluation.issue?.criterion ?? "ALL PASSED"}</dd></div><div><dt>Applicability</dt><dd>{detail.evaluation.issue ? "APPLICABLE" : "EVALUATED"}</dd></div><div><dt>Provider calls</dt><dd>{detail.evaluation.providerCalls}</dd></div><div><dt>Data source</dt><dd>STATIC DEMO</dd></div></dl></details></aside>
      </> : <div className="panel conversation-empty"><strong>Conversation details are unavailable</strong><p>This demo fixture does not contain a transcript or evaluation for “{selectedId}”.</p><Link className="button" href={`/app/runs/${id}?conversation=CONV-02`}>Open available demo</Link></div>}
    </section>
  </div>;
}

function ApiUnavailableState() {
  return <div className="page-stack"><div className="breadcrumb"><Link href="/app/runs">Test Runs</Link><span>/</span><span>demo</span></div><PageHeader title="Demo API Run" description="eval_core result via local API"/><section className="panel api-unavailable" role="status"><span className="demo-state">API unavailable</span><h2>Run API unavailable</h2><p>Start the Python API on port 8000 and reload this page.</p><code>PYTHONPATH=src uvicorn eval_api.app:app --reload --port 8000</code><Link className="button" href="/app/runs">Back to Test Runs</Link></section></div>;
}
