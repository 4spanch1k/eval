export type AgentOrbSize = "sm" | "md" | "lg";

type AgentOrbTone = "azure" | "violet" | "coral" | "lime" | "amber" | "rose";

const toneByAgentId: Record<string, AgentOrbTone> = {
  "demo-store-agent": "azure",
  "support-bot": "violet",
  "booking-assistant": "coral",
  "hr-onboarding-agent": "lime",
  "payment-processor": "amber",
  "faq-bot": "rose",
};

const initialByAgentId: Record<string, string> = {
  "demo-store-agent": "D",
  "support-bot": "S",
  "booking-assistant": "B",
  "hr-onboarding-agent": "H",
  "payment-processor": "P",
  "faq-bot": "F",
};

export function AgentOrb({ agentId, size = "sm" }: { agentId: string; size?: AgentOrbSize }) {
  const tone = toneByAgentId[agentId] ?? "azure";
  const initial = initialByAgentId[agentId] ?? "A";

  return (
    <span aria-hidden="true" className={`agent-orb agent-orb-${tone} agent-orb-${size}`}>
      <span>{initial}</span>
    </span>
  );
}
