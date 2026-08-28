import Link from "next/link";
import type { ReactNode } from "react";
import { PageHeader, StatusBadge, VerdictBadge } from "@/components/ui";
import type {
  ApiRunStatus,
  ApiSeverity,
  ApiSpeaker,
  ApiVerdict,
  ConversationResultResponse,
  EvidenceKind,
  EvidenceResponse,
  IssueResponse,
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
  const runVerdict: Verdict = run.status === "incomplete" ? "Inconclusive" : run.summary.failed > 0 ? "Fail" : "Pass";
  const transient = presentation === "transient";

  return <div className="page-stack api-run-detail">
    {transient ? <div className="transient-result-header"><div><span>Evaluation result</span><h2>{run.id}</h2><p>Returned by the Eval API for this request. This result is not persisted.</p></div><div className="transient-result-meta"><span className="source-label">Transient result · Not saved</span><StatusBadge value={toUiStatus(run.status)}/></div></div> : <><div className="breadcrumb"><Link href="/app/runs">Test Runs</Link><span>/</span><span>{run.id}</span></div><PageHeader title="Demo API Run" description="Actionable evaluator output from eval_core through the local API." actions={<><span className="source-label">Evaluated by eval_core</span><StatusBadge value={toUiStatus(run.status)}/></>}/></>}

    <section className="api-run-summary" aria-label="Run summary">
      <SummaryStat label="Run verdict" value={<VerdictBadge value={runVerdict}/>} detail={issueCount ? `${issueCount} issue${issueCount === 1 ? "" : "s"} to review` : run.status === "incomplete" ? "Result is incomplete" : "No issues reported"} href="#issues"/>
      <SummaryStat label="Conversations" value={String(run.summary.total)} detail={`${run.summary.passed} passed · ${run.summary.failed} failed`} href="#conversations"/>
      <SummaryStat label="Issues" value={String(issueCount)} detail={issueCount ? "Open evidence below" : "Clean result"} href="#issues"/>
      <SummaryStat label="Provider calls" value={providerCalls === null ? "—" : String(providerCalls)} detail="Secondary run metadata" href="#provider-calls"/>
    </section>

    <section className="run-workspace actionable-run-workspace" id="conversations">
      <aside className="panel conversation-rail"><div className="section-heading"><div><span className="eyebrow">Run scope</span><h2>Conversations</h2><p>{run.conversations.length} returned by the API</p></div></div>{run.conversations.length ? <nav aria-label="Run conversations">{run.conversations.map((item) => transient ? <div className={`transient-conversation ${item.id === selectedId ? "active" : ""}`} key={item.id}><span><strong>{item.name}</strong><small>{item.id} · {providerCallLabel(item.provider_calls)}</small></span><VerdictBadge value={toUiVerdict(item.verdict)}/></div> : <Link className={item.id === selectedId ? "active" : ""} href={`/app/runs/demo?conversation=${encodeURIComponent(item.id)}`} key={item.id}><span><strong>{item.name}</strong><small>{item.id} · {providerCallLabel(item.provider_calls)}</small></span><VerdictBadge value={toUiVerdict(item.verdict)}/></Link>)}</nav> : <div className="evaluation-empty"><strong>No conversations returned</strong><span>The API response does not contain conversation results.</span></div>}</aside>

      {selectedConversation ? <>
        <article className="panel issue-panel" id="issues" aria-labelledby="issues-heading"><div className="issue-panel-heading"><div><span className="eyebrow">Selected conversation</span><h2 id="issues-heading">{selectedConversation.name}</h2><p>Trace each issue from the applied trigger to the agent response and expected rule.</p></div><VerdictBadge value={toUiVerdict(selectedConversation.verdict)}/></div><ApiIssueList conversation={selectedConversation}/></article>
        <ApiEvaluationInspector conversation={selectedConversation} runStatus={run.status}/>
      </> : <div className="panel conversation-empty"><strong>Conversation details are unavailable</strong><p>The API did not return a conversation matching “{selectedId ?? "not selected"}”. No static demo content has been substituted.</p>{defaultConversation && !transient ? <Link className="button" href={`/app/runs/demo?conversation=${encodeURIComponent(defaultConversation.id)}`}>Open available conversation</Link> : <Link className="button" href="/app/runs">Back to Test Runs</Link>}</div>}
    </section>
  </div>;
}

function SummaryStat({ label, value, detail, href }: { label: string; value: ReactNode; detail: string; href: string }) {
  return <Link className="api-summary-stat" href={href}><span>{label}</span><strong>{value}</strong><small>{detail}</small></Link>;
}

function ApiIssueList({ conversation }: { conversation: ConversationResultResponse }) {
  if (!conversation.issues.length) {
    return <div className={`run-empty-state ${conversation.verdict === "pass" ? "is-pass" : "is-incomplete"}`} role="status"><span className="empty-state-mark" aria-hidden="true"/><div><h3>{conversation.verdict === "pass" ? "No issues found" : "No issues returned"}</h3><p>{conversation.verdict === "pass" ? "This conversation passed without evaluator-reported issues." : "The API returned no issue objects for this conversation."}</p></div></div>;
  }

  return <div className="issue-list">{conversation.issues.map((issue, index) => <ApiIssue key={issue.id} issue={issue} index={index}/>)}</div>;
}

function ApiIssue({ issue, index }: { issue: IssueResponse; index: number }) {
  const triggerEvidence = issue.evidence.filter((evidence) => evidence.kind === "trigger");
  const violationEvidence = issue.evidence.filter((evidence) => evidence.kind === "violation");

  return <article className={`actionable-issue actionable-issue-${issue.severity}`} id={`issue-${issue.id}`}>
    <header className="actionable-issue-heading"><div className="issue-title-wrap"><span className="issue-index" aria-hidden="true">{String(index + 1).padStart(2, "0")}</span><div><span className="issue-category">{categoryLabel(issue.category)}</span><h3>{issue.message}</h3></div></div><span className={`issue-severity ${severityClass(issue.severity)}`}><i aria-hidden="true"/>{issue.severity}</span></header>
    <p className="issue-explanation">{issue.explanation}</p>
    <div className="issue-evidence-flow"><EvidenceGroup idPrefix={issue.id} kind="trigger" evidence={triggerEvidence}/><EvidenceGroup idPrefix={issue.id} kind="violation" evidence={violationEvidence}/></div>
    <div className="issue-context-grid">
      <section className="issue-context-block"><h4>Expected behavior</h4><p>{issue.criterion_text ?? "No criterion text returned by the API."}</p>{issue.criterion_id ? <code>{issue.criterion_id}</code> : null}</section>
      {issue.severity_reason ? <section className="issue-context-block"><h4>Severity rationale</h4><p>{issue.severity_reason}</p></section> : null}
    </div>
  </article>;
}

function EvidenceGroup({ idPrefix, kind, evidence }: { idPrefix: string; kind: EvidenceKind; evidence: EvidenceResponse[] }) {
  const trigger = kind === "trigger";
  const title = trigger ? "Trigger" : "Agent response";
  const emptyText = trigger ? "No trigger evidence returned by the API." : "No agent response evidence returned by the API.";
  const headingId = `${idPrefix}-${kind}-evidence-heading`;

  return <section className={`evidence-group evidence-group-${kind}`} aria-labelledby={headingId}><header><h4 id={headingId}><span className="evidence-kind-mark" aria-hidden="true"/>{title}</h4><span>{evidence.length} item{evidence.length === 1 ? "" : "s"}</span></header>{evidence.length ? <ol>{evidence.map((item, index) => <li id={`evidence-${idPrefix}-${kind}-${item.turn_index}-${index}`} key={`${kind}-${item.turn_index}-${index}`}><div className="evidence-meta"><span>Turn {item.turn_index}</span><span>{speakerLabel(item.speaker)}</span></div><p>{item.text}</p></li>)}</ol> : <p className="evidence-empty">{emptyText}</p>}</section>;
}

function ApiEvaluationInspector({ conversation, runStatus }: { conversation: ConversationResultResponse; runStatus: ApiRunStatus }) {
  return <aside className="panel inspector run-context-panel" id="provider-calls"><div className="inspector-header"><div><span className="eyebrow">Run context</span><h2>Evaluation</h2></div><VerdictBadge value={toUiVerdict(conversation.verdict)}/></div><dl className="run-context-list"><div><dt>Run status</dt><dd>{toUiStatus(runStatus)}</dd></div><div><dt>Evaluation completeness</dt><dd>{conversation.complete ? "Complete" : "Incomplete"}</dd></div><div><dt>Issues</dt><dd>{conversation.issues.length} returned</dd></div></dl><details open><summary>Provider call summary</summary><dl><div><dt>Provider calls</dt><dd>{conversation.provider_calls ?? "Not provided"}</dd></div><div><dt>Detailed call trace</dt><dd>Not exposed by API</dd></div><div><dt>Data source</dt><dd>eval_core · local API</dd></div></dl></details></aside>;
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

function categoryLabel(value: IssueResponse["category"]): string {
  return value.replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function severityClass(value: ApiSeverity): string {
  return `severity-${value}`;
}
