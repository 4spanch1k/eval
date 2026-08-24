import Link from "next/link";
import { MetricCard, PageHeader, VerdictBadge } from "@/components/ui";
import { benchmarkFixtures } from "@/lib/product-data";

export default function BenchmarksPage() {
  return <div className="page-stack"><PageHeader title="Benchmarks" description="Frozen evaluator fixtures and deterministic quality baselines." actions={<span className="demo-state">Offline benchmark</span>}/>
    <section className="metric-grid four"><MetricCard label="Verdict Accuracy" value="100%"/><MetricCard label="Category Precision" value="100%"/><MetricCard label="Category Recall" value="100%"/><MetricCard label="Provider Calls" value="37" detail="optimized baseline" delta="-26%"/></section>
    <section className="panel"><div className="section-heading"><div><h2>Frozen fixtures</h2><p>Static snapshot of the offline CLI benchmark; no Web execution is available</p></div><span className="quiet-meta">4 fixtures</span></div><div className="table-scroll"><table><thead><tr><th>Fixture</th><th>Expected</th><th>Detected categories</th><th>Calls</th><th>Demo</th></tr></thead><tbody>{benchmarkFixtures.map((fixture) => <tr key={fixture.id}><td className="cell-strong">{fixture.label}<small className="cell-subtitle">{fixture.id}</small></td><td><VerdictBadge value={fixture.verdict}/></td><td>{fixture.categories}</td><td>{fixture.calls}</td><td><Link className="table-link" href="/app/runs/RUN-1247">Open demo run</Link></td></tr>)}</tbody></table></div></section>
  </div>;
}
