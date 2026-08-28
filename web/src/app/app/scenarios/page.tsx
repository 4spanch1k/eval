import Link from "next/link";
import { PageHeader, PrimaryLink, SearchField, FilterButton, VerdictBadge } from "@/components/ui";
import { scenarios } from "@/lib/product-data";

export default function ScenariosPage() {
  return <div className="page-stack">
    <PageHeader title="Scenarios" description="Browse and manage test scenarios for your agents." actions={<div className="toolbar"><SearchField placeholder="Search scenarios"/><FilterButton>Language</FilterButton><PrimaryLink href="/app/scenarios/new">＋ Create Scenario</PrimaryLink></div>} />
    <section className="plain-section"><div className="section-heading"><div><span className="eyebrow">Evaluation contracts</span><h2>Scenario library</h2><p>Tester context and evaluator rules remain isolated from each other.</p></div><span className="quiet-meta">6 demo scenarios</span></div><div className="table-scroll"><table><thead><tr><th>Scenario</th><th>Language</th><th>Persona</th><th>Goal</th><th>Executions</th><th>Pass Rate</th><th>Last Result</th></tr></thead><tbody>{scenarios.map((scenario) => <tr key={scenario.name}><td><Link className="table-link table-link-strong" href={`/app/scenarios/${scenario.id}`}>{scenario.name}</Link></td><td><span className="language-pill">{scenario.language}</span></td><td>{scenario.persona}</td><td className="goal-cell">{scenario.goal}</td><td>{scenario.executions}</td><td>{scenario.passRate}%</td><td><VerdictBadge value={scenario.result}/></td></tr>)}</tbody></table></div><footer className="table-footer"><span>Static demo records</span><div><button disabled type="button">Previous</button><button disabled title="Pagination requires API data" type="button">Next · Requires API</button></div></footer></section>
  </div>;
}
