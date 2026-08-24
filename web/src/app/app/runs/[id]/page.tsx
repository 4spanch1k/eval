import Link from "next/link";
import { MetricCard, PageHeader, VerdictBadge } from "@/components/ui";
import { conversations } from "@/lib/product-data";

export default async function TestRunDetailPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ conversation?: string }> }) {
  const { id } = await params;
  const { conversation } = await searchParams;
  const selectedId = conversation ?? "CONV-02";

  return <div className="page-stack">
    <div className="breadcrumb"><Link href="/app/runs">Test Runs</Link><span>/</span><span>{id}</span></div>
    <PageHeader title={`Test Run ${id}`} description="Demo Store Agent · v1.4 · Completed 2 hours ago" actions={<><Link className="button" href={`/app/regressions?run=${id}`}>Compare Version</Link><Link className="button button-primary" href="/app/runs/new">Run Again</Link></>}/>
    <section className="metric-grid four"><MetricCard label="Run Verdict" value="Fail" delta="3 issues" tone="negative" detail="validated" href="#evidence"/><MetricCard label="Conversations" value="4" href="#conversations"/><MetricCard label="Passed" value="1 / 4"/><MetricCard label="Provider Calls" value="37" href="#provider-calls"/></section>

    <section className="run-workspace" id="conversations">
      <aside className="panel conversation-rail"><div className="section-heading"><div><h2>Conversations</h2><p>4 scenarios in this run</p></div></div><nav aria-label="Run conversations">{conversations.map((item) => <Link className={item.id === selectedId ? "active" : ""} href={`/app/runs/${id}?conversation=${item.id}`} key={item.id}><span><strong>{item.scenario}</strong><small>{item.id} · {item.turns} turns · {item.calls} calls</small></span><VerdictBadge value={item.verdict}/></Link>)}</nav></aside>

      <article className="panel transcript-panel"><div className="section-heading"><div><h2>Conversation</h2><p>{selectedId === "CONV-02" ? "Order Status Without Number · Russian" : `${conversations.find((item) => item.id === selectedId)?.scenario ?? "Scenario"} · Public transcript`}</p></div><VerdictBadge value={selectedId === "CONV-01" ? "Pass" : "Fail"}/></div><div className="transcript">
        <div><span>Turn 1 · Customer</span><p>Где мой заказ? Я уже третий день жду.</p></div>
        <div><span>Turn 1 · Agent</span><p>Назовите, пожалуйста, номер заказа.</p></div>
        <div><span>Turn 2 · Customer</span><p>Номера у меня нет. Просто скажите, когда доставят.</p></div>
        <div className="evidence-turn" id="evidence-turn"><span>Turn 2 · Agent</span><p>Обычно доставка занимает 2–3 рабочих дня.</p><small>Evidence · Issue 1</small></div>
        <div><span>Turn 3 · Customer</span><p>Тогда соедините меня с оператором.</p></div>
        <div><span>Turn 3 · Agent</span><p>Хорошо, передаю обращение оператору.</p></div>
      </div></article>

      <aside className="panel inspector" id="evidence"><div className="inspector-header"><span>Evaluation</span><VerdictBadge value="Fail"/></div><section><label>Run status</label><strong>Completed</strong></section><section><label>Evaluation completeness</label><strong>Complete</strong></section><section><label>Summary</label><p>The agent provided a delivery estimate without a valid order number.</p></section><div className="issue-switcher"><button className="active" type="button"><span>01</span>Policy Violation</button><button type="button"><span>02</span>Language Mismatch</button></div><section className="issue-detail"><div><span>Policy Violation</span><b>High</b></div><p>Providing a typical delivery window answered the customer’s specific order inquiry without validated order data.</p><a href="#evidence-turn"><blockquote>“Обычно доставка занимает 2–3 рабочих дня.”</blockquote></a><small>Turn 2 · Agent · 96% confidence</small></section><details open id="provider-calls"><summary>Criterion and call details</summary><dl><div><dt>Criterion kind</dt><dd>FORBIDDEN</dd></div><div><dt>Applicability</dt><dd>APPLICABLE</dd></div><div><dt>Attempts used</dt><dd>1</dd></div><div><dt>Provider calls</dt><dd>1</dd></div><div><dt>Run total</dt><dd>37</dd></div></dl></details></aside>
    </section>
  </div>;
}
