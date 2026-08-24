import { PageHeader } from "@/components/ui";

export default function SettingsPage() {
  return <div className="page-stack narrow-page"><PageHeader title="Settings" description="Static preview of workspace and provider configuration."/><section className="panel settings-list"><div><span><strong>Provider configuration</strong><small>DeepSeek · Demo configuration only</small></span><span className="connection-state disconnected">Not connected to API</span></div><div><span><strong>Demo data</strong><small>Static interface fixtures are currently enabled</small></span><button className="button" disabled title="Configuration requires API" type="button">Manage · Requires API</button></div><div><span><strong>Evaluator</strong><small>Criterion Evaluator V2 · static optimized baseline</small></span><span className="quiet-meta">37 demo calls</span></div></section></div>;
}
