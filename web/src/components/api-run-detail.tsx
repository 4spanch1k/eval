import Link from "next/link";
import { MetricCard, PageHeader, StatusBadge, VerdictBadge } from "@/components/ui";
import type {
  ApiRunStatus,
  ApiSeverity,
  ApiSpeaker,
  ApiVerdict,
  ConversationResultResponse,
  RunDetailResponse,
} from "@/lib/eval-api";
import type { RunStatus, Verdict } from "@/lib/product-data";

type ApiRunDetailProps = {
  run: RunDetailResponse;
  selectedConversationId?: string;
  presentation?: "page" | "transient";
};

export function ApiRunDetail({ run, selectedConversationId, presentation = "page" }: ApiRunDetailProps) {
  const defaultConversation = run.conversations[0];
  const selectedId = selectedConversationId ?? defaultConversation?.id;
  const selectedConversation = run.conversations.find((item) => item.id === selectedId);
  const issueCount = run.conversations.reduce((total, item) => total + item.issues.length, 0);
  const providerCalls = sumProviderCalls(run.conversations);
  const runVerdict: Verdict = run.summary.failed > 0 ? "Fail" : "Pass";
  const transient = presentation === "transient";

  return <div className="page-stack">
    {transient ? <div className="transient-result-header"><div><span>Evaluation result</span><h2>{run.id}</h2><p>Returned by the Eval API for this request. This result is not persisted.</p></div><StatusBadge value={toUiStatus(run.status)}/></div> : <><div className="breadcrumb"><Link href="/app/runs">Test Runs</Link><span>/</span><span>{run.id}</span></div><PageHeader title="Demo API Run" description="Real evaluator output from eval_core through the local API." actions={<><span className="demo-state">eval_core result via local API</span><StatusBadge value={toUiStatus(run.status)}/></>}/></>}
    <section className="metric-grid four"><MetricCard label="Run Verdict" value={runVerdict} delta={issueCount ? `${issueCount} issues` : undefined} tone={issueCount ? "negative" : "positive"} detail="API result" href="#evidence"/><MetricCard label="Conversations" value={String(run.summary.total)} href="#conversations"/><MetricCard label="Passed" value={`${run.summary.passed} / ${run.summary.total}`}/><MetricCard label="Provider Calls" value={providerCalls === null ? "Not provided" : String(providerCalls)} href="#provider-calls"/></section>

    <section className="run-workspace" id="conversations">
      <aside className="panel conversation-rail"><div className="section-heading"><div><h2>Conversations</h2><p>{run.conversations.length} returned by the API</p></div></div>{run.conversations.length ? <nav aria-label="Run conversations">{run.conversations.map((item) => transient ? <div className={`transient-conversation ${item.id === selectedId ? "active" : ""}`} key={item.id}><span><strong>{item.name}</strong><small>{item.id} · {providerCallLabel(item.provider_calls)}</small></span><VerdictBadge value={toUiVerdict(item.verdict)}/></div> : <Link className={item.id === selectedId ? "active" : ""} href={`/app/runs/demo?conversation=${encodeURIComponent(item.id)}`} key={item.id}><span><strong>{item.name}</strong><small>{item.id} · {providerCallLabel(item.provider_calls)}</small></span><VerdictBadge value={toUiVerdict(item.verdict)}/></Link>)}</nav> : <div className="evaluation-empty"><strong>No conversations returned</strong><span>The API response does not contain conversation results.</span></div>}</aside>

      {selectedConversation ? <>
        <article className="panel transcript-panel"><div className="section-heading"><div><h2>Evidence</h2><p>Exact evaluator evidence exposed by the API</p></div><VerdictBadge value={toUiVerdict(selectedConversation.verdict)}/></div><div className="transcript evidence-list">
          {selectedConversation.issues.flatMap((issue) => issue.evidence.map((evidence, index) => <div className="evidence-turn" id={`evidence-${issue.id}-${index}`} key={`${issue.id}-${evidence.turn_index}-${index}`}><span>Turn {evidence.turn_index} · {speakerLabel(evidence.speaker)}</span><p>{evidence.text}</p><small>Evidence · {issue.category.replaceAll("_", " ")}</small></div>))}
          {selectedConversation.issues.every((issue) => issue.evidence.length === 0) ? <div className="evaluation-empty"><strong>No evidence returned</strong><span>The API did not provide evidence for this conversation.</span></div> : null}
        </div></article>

        <ApiEvaluationInspector conversation={selectedConversation} runStatus={run.status}/>
      </> : <div className="panel conversation-empty"><strong>Conversation details are unavailable</strong><p>The API did not return a conversation matching “{selectedId ?? "not selected"}”. No static demo content has been substituted.</p>{defaultConversation && !transient ? <Link className="button" href={`/app/runs/demo?conversation=${encodeURIComponent(defaultConversation.id)}`}>Open available conversation</Link> : <Link className="button" href="/app/runs">Back to Test Runs</Link>}</div>}
    </section>
  </div>;
}

function ApiEvaluationInspector({ conversation, runStatus }: { conversation: ConversationResultResponse; runStatus: ApiRunStatus }) {
  return <aside className="panel inspector" id="evidence"><div className="inspector-header"><span>Evaluation</span><VerdictBadge value={toUiVerdict(conversation.verdict)}/></div><section><label>Run status</label><strong>{toUiStatus(runStatus)}</strong></section><section><label>Evaluation completeness</label><strong>{conversation.complete ? "Complete" : "Incomplete"}</strong></section><section><label>Issues</label><p>{conversation.issues.length} returned by eval_core.</p></section>
    {conversation.issues.length ? conversation.issues.map((issue) => <section className="issue-detail" key={issue.id}><div><span>{issue.message}</span><b className={severityClass(issue.severity)}>{issue.severity}</b></div><p>{issue.explanation}</p>{issue.evidence.map((evidence, index) => <a href={`#evidence-${issue.id}-${index}`} key={`${issue.id}-link-${index}`}><blockquote>“{evidence.text}”</blockquote><small>Turn {evidence.turn_index} · {speakerLabel(evidence.speaker)}</small></a>)}<dl className="criterion-details"><div><dt>Category</dt><dd>{issue.category}</dd></div><div><dt>Criterion ID</dt><dd>{issue.criterion_id ?? "Not provided by API"}</dd></div><div><dt>Criterion</dt><dd>{issue.criterion_text ?? "Not provided by API"}</dd></div></dl></section>) : <div className="evaluation-empty"><strong>No issues returned</strong><span>The evaluated conversation passed without reported issues.</span></div>}
    <details open id="provider-calls"><summary>Provider call summary</summary><dl><div><dt>Provider calls</dt><dd>{conversation.provider_calls ?? "Not provided by API"}</dd></div><div><dt>Detailed call trace</dt><dd>Not exposed by API</dd></div><div><dt>Data source</dt><dd>LOCAL EVAL API</dd></div></dl></details>
  </aside>;
}

function sumProviderCalls(conversations: ConversationResultResponse[]): number | null {
  const available = conversations.map((item) => item.provider_calls).filter((value): value is number => value !== null);
  return available.length ? available.reduce((total, value) => total + value, 0) : null;
}

function providerCallLabel(value: number | null): string {
  return value === null ? "calls not provided" : `${value} provider calls`;
}

function toUiVerdict(value: ApiVerdict): Verdict {
  return value === "pass" ? "Pass" : "Fail";
}

function toUiStatus(value: ApiRunStatus): RunStatus {
  return value === "completed" ? "Completed" : "Incomplete";
}

function speakerLabel(value: ApiSpeaker): string {
  return value === "user" ? "User" : value === "agent" ? "Agent" : "System";
}

function severityClass(value: ApiSeverity): string {
  return `severity ${value}`;
}
