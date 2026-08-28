import Link from "next/link";
import { AgentOrb } from "@/components/agent-orb";
import { Icon, type IconName } from "@/components/icons";
import { PageHeader, PrimaryLink } from "@/components/ui";
import { agents } from "@/lib/product-data";

const statusByAgent: Record<string, { label: "Pending" | "In Progress"; tone: "pending" | "progress" }> = {
  "demo-store-agent": { label: "Pending", tone: "pending" },
  "support-bot": { label: "In Progress", tone: "progress" },
  "booking-assistant": { label: "Pending", tone: "pending" },
  "hr-onboarding-agent": { label: "In Progress", tone: "progress" },
  "payment-processor": { label: "In Progress", tone: "progress" },
  "faq-bot": { label: "Pending", tone: "pending" },
};

function ActionIcon({ name, label, href, disabled = false }: { name: IconName; label: string; href?: string; disabled?: boolean }) {
  const className = "agent-action";
  if (href) {
    return <Link className={className} href={href} aria-label={label} title={label}><Icon name={name} /></Link>;
  }

  return <button className={className} type="button" aria-label={label} title={label} disabled={disabled}><Icon name={name} /></button>;
}

export default function AgentsPage() {
  return <div className="page-stack agents-page">
    <PageHeader title="Agents" description="Manage and monitor your AI agents." actions={<PrimaryLink href="/app/agents/new">＋ Add Agent</PrimaryLink>} />
    <section className="panel agents-management-panel" id="agent-list">
      <div className="agents-management-heading">
        <div>
          <h2>Manage Agents</h2>
          <p>Review your agents, current runs and evaluation status.</p>
        </div>
        <Link className="agents-view-all" href="#agent-list">View All</Link>
      </div>
      <div className="agent-management-table" role="table" aria-label="Manage agents">
        <div className="agent-management-header" role="row">
          <span role="columnheader">Agent</span>
          <span role="columnheader">Context</span>
          <span role="columnheader">Last run</span>
          <span role="columnheader">Pass rate</span>
          <span role="columnheader">Status</span>
          <span role="columnheader">Action</span>
        </div>
        <div role="rowgroup">
          {agents.map((agent) => {
            const status = statusByAgent[agent.id] ?? { label: "Pending" as const, tone: "pending" as const };
            return <div className="agent-management-item" key={agent.id}>
              <div className="agent-management-row" role="row">
                <div className="agent-management-agent" role="cell">
                  <AgentOrb agentId={agent.id} />
                  <div className="agent-management-agent-copy">
                    <Link className="table-link table-link-strong" href={`/app/agents/${agent.id}`}>{agent.name}</Link>
                    <small>{agent.version}</small>
                  </div>
                </div>
                <div className="agent-context" role="cell">
                  <strong>Voice evaluation</strong>
                  <small>{agent.languages.join(" · ")}</small>
                </div>
                <div className="agent-run-date" role="cell"><Icon name="calendar" />{agent.lastRun}</div>
                <strong className="agent-rate" role="cell">{agent.passRate}%</strong>
                <span className={`agent-status agent-status-${status.tone}`} role="cell"><Icon name={status.tone === "pending" ? "clock" : "progress"} />{status.label}</span>
                <div className="agent-actions" role="cell">
                  <ActionIcon name="view" label={`View ${agent.name}`} href={`/app/agents/${agent.id}`} />
                  <ActionIcon name="edit" label={`Edit ${agent.name}`} href={`/app/agents/${agent.id}`} />
                  <ActionIcon name="trash" label={`Delete ${agent.name}`} disabled />
                </div>
              </div>
            </div>;
          })}
        </div>
      </div>
    </section>
  </div>;
}
