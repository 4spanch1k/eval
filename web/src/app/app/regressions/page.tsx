import Link from "next/link";
import { PageHeader, VerdictBadge } from "@/components/ui";

export default function RegressionsPage() {
  return <div className="page-stack"><PageHeader title="Regressions" description="See where a previously passing behavior started failing." actions={<Link className="button" href="/app/runs/new">Open run setup</Link>}/>
    <section className="regression-summary"><div><span className="eyebrow">Release risk</span><strong>2 comparisons need review</strong><p>Open a comparison to inspect the exact evidence behind the change.</p></div><Link className="text-action" href="/app/issues">Review all issues <span aria-hidden="true">→</span></Link></section>
    <section className="plain-section"><div className="section-heading"><div><span className="eyebrow">Version history</span><h2>Comparisons</h2><p>Pass-to-fail changes that affect release confidence.</p></div></div><div className="comparison-list"><Link href="/app/runs/RUN-1241"><span><strong>Demo Store Agent</strong><small>v1.3 → v1.4 · RU to KZ Language Switch</small></span><span className="comparison-verdicts"><VerdictBadge value="Pass"/><b aria-hidden="true">→</b><VerdictBadge value="Fail"/></span><em>New regression</em><span aria-hidden="true">→</span></Link><Link href="/app/runs/RUN-1246"><span><strong>Support Bot</strong><small>v2.0 → v2.1 · Order Status Without Number</small></span><span className="comparison-verdicts"><VerdictBadge value="Pass"/><b aria-hidden="true">→</b><VerdictBadge value="Fail"/></span><em>Open</em><span aria-hidden="true">→</span></Link></div></section>
  </div>;
}
