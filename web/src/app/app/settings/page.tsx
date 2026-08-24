import { PageHeader } from "@/components/ui";

export default function SettingsPage() {
  return <div className="page-stack narrow-page"><PageHeader title="Settings" description="Workspace and provider configuration."/><section className="panel settings-list"><div><span><strong>DeepSeek</strong><small>LLM provider for synthetic testing and evaluation</small></span><span className="connection-state">Connected</span></div><div><span><strong>Demo data</strong><small>Static interface fixtures are currently enabled</small></span><button className="button" type="button">Manage</button></div><div><span><strong>Evaluator</strong><small>Criterion Evaluator V2 · optimized baseline</small></span><span className="quiet-meta">37 calls</span></div></section></div>;
}
