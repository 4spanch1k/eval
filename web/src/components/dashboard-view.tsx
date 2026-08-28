"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { AgentOrb } from "@/components/agent-orb";
import { Icon } from "@/components/icons";
import { StatusBadge, VerdictBadge } from "@/components/ui";
import { agents, issues, runs } from "@/lib/product-data";

const contexts = [
  { id: "demo-canonical-only", label: "Demo Store · canonical rules", description: "Delivery, order status and return-policy contract." },
  { id: "multilingual-voice", label: "Multilingual voice · RU / KZ", description: "Language switching and escalation contract." },
];

const recentRuns = runs.slice(0, 4);

export function DashboardView() {
  const [agentId, setAgentId] = useState<string>(agents[0].id);
  const [contextId, setContextId] = useState(contexts[0].id);
  const selectedAgent = useMemo(() => agents.find((agent) => agent.id === agentId) ?? agents[0], [agentId]);
  const selectedContext = contexts.find((context) => context.id === contextId) ?? contexts[0];
  const setupHref = `/app/runs/new?agent=${encodeURIComponent(selectedAgent.id)}&evaluation_context_id=${encodeURIComponent(selectedContext.id)}`;

  return <div className="page-stack overview-page">
    <header className="page-header overview-header"><div><span className="eyebrow">Release decision</span><h1>Overview</h1><p>Run a focused evaluation and decide whether this agent version is safe to ship.</p></div><Link className="button button-primary" href={setupHref}>Run Evaluation <span aria-hidden="true">→</span></Link></header>

    <section className="evaluation-launcher" aria-labelledby="evaluation-launcher-title">
      <div className="evaluation-launcher-copy"><span className="step-index">01</span><div><h2 id="evaluation-launcher-title">Set up an evaluation</h2><p>Choose the agent and the contract that will judge this call. Context is always explicit.</p></div></div>
      <div className="evaluation-launcher-controls">
        <label><span>Agent</span><select aria-label="Select agent" onChange={(event) => setAgentId(event.target.value)} value={agentId}>{agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.name} · {agent.version}</option>)}</select></label>
        <label><span>Evaluation context</span><select aria-label="Select evaluation context" onChange={(event) => setContextId(event.target.value)} value={contextId}>{contexts.map((context) => <option key={context.id} value={context.id}>{context.label}</option>)}</select></label>
        <Link className="button button-primary" href={setupHref}>Continue <span aria-hidden="true">→</span></Link>
      </div>
      <p className="field-hint"><Icon name="issues"/>{selectedContext.description}</p>
    </section>

    <section className="decision-section" aria-labelledby="decision-title">
      <div className="section-heading"><div><span className="eyebrow">Latest completed run</span><h2 id="decision-title">Do not ship this version yet</h2><p>Demo Store Agent · v1.4 · RUN-1247</p></div><div className="decision-result"><VerdictBadge value="Fail"/><strong>DO NOT SHIP</strong></div></div>
      <div className="decision-meta"><span><strong>3</strong> issues to review</span><span><strong>2</strong> critical or high severity</span><span><strong>24</strong> conversations evaluated</span><Link href="/app/runs/RUN-1247">Open run details <span aria-hidden="true">→</span></Link></div>
    </section>

    <section className="overview-columns">
      <article className="plain-section issue-preview"><div className="section-heading"><div><h2>What is blocking release</h2><p>Evidence-backed findings from the latest run.</p></div><Link href="/app/issues">All issues <span aria-hidden="true">→</span></Link></div><div className="issue-preview-list">{issues.slice(0, 3).map((issue) => <Link className="issue-preview-row" href="/app/runs/RUN-1246" key={`${issue.category}-${issue.scenario}`}><span className={`severity-mark ${issue.severity.toLowerCase()}`} aria-hidden="true"/><span><strong>{issue.category}</strong><small>{issue.scenario} · {issue.agent}</small></span><b>{issue.severity}</b><span aria-hidden="true">→</span></Link>)}</div></article>
      <article className="plain-section next-step"><span className="eyebrow">Next step</span><h2>Inspect the evidence</h2><p>Open the failed conversation to see the exact agent response, violated rule, and recommended fix.</p><Link className="text-action" href="/app/runs/RUN-1246?conversation=CONV-02">View evidence <span aria-hidden="true">→</span></Link></article>
    </section>

    <section className="plain-section recent-runs"><div className="section-heading"><div><h2>Recent test runs</h2><p>Open a run to inspect conversations and evaluator context.</p></div><Link href="/app/runs">View all runs <span aria-hidden="true">→</span></Link></div><div className="recent-run-list">{recentRuns.map((run) => <Link className="recent-run-row" href={`/app/runs/${run.id}`} key={run.id}><span className="recent-run-id"><strong>{run.id}</strong><small>{run.started}</small></span><span className="recent-run-agent"><AgentOrb agentId={run.agent.toLowerCase().replaceAll(" ", "-")} size="sm"/>{run.agent}<small>{run.version}</small></span><span>{run.conversations} conversations</span><VerdictBadge value={run.verdict}/><StatusBadge value={run.status}/><span aria-hidden="true">→</span></Link>)}</div></section>
  </div>;
}
