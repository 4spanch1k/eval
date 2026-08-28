import Link from "next/link";
import { PageHeader, VerdictBadge } from "@/components/ui";
import { benchmarkFixtures } from "@/lib/product-data";

export default function BenchmarksPage() {
  return <div className="page-stack"><PageHeader title="Benchmarks" description="Frozen fixtures used to validate evaluator behavior before release." actions={<span className="demo-state">Offline benchmark</span>}/>
    <section className="benchmark-note"><span className="eyebrow">Baseline</span><strong>4 frozen fixtures · read-only</strong><p>These results belong to the Python evaluator and are shown here as a reference, not as a live web run.</p></section>
    <section className="plain-section"><div className="section-heading"><div><span className="eyebrow">Fixture set</span><h2>Frozen fixtures</h2><p>Expected verdicts and detected categories for the current baseline.</p></div><span className="quiet-meta">4 fixtures</span></div><div className="table-scroll"><table><thead><tr><th>Fixture</th><th>Expected</th><th>Detected categories</th><th>Calls</th><th>Demo</th></tr></thead><tbody>{benchmarkFixtures.map((fixture) => <tr key={fixture.id}><td className="cell-strong">{fixture.label}<small className="cell-subtitle">{fixture.id}</small></td><td><VerdictBadge value={fixture.verdict}/></td><td>{fixture.categories}</td><td>{fixture.calls}</td><td><Link className="table-link" href="/app/runs/RUN-1247">Open demo run</Link></td></tr>)}</tbody></table></div></section>
  </div>;
}
