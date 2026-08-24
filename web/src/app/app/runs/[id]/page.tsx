import Link from "next/link";
import { MetricCard, PageHeader, VerdictBadge } from "@/components/ui";

export default async function TestRunDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return <div className="page-stack">
    <PageHeader title={`Test Run ${id}`} description="Demo Store Agent · v1.4 · Completed 2 hours ago" actions={<Link className="button button-primary" href="/app/runs/new">Run Again</Link>}/>
    <section className="metric-grid four"><MetricCard label="Overall Verdict" value="Fail" delta="3 issues" tone="negative" detail="validated"/><MetricCard label="Conversations" value="4"/><MetricCard label="Passed" value="1"/><MetricCard label="Provider Calls" value="37"/></section>
    <section className="conversation-layout">
      <article className="panel transcript-panel"><div className="section-heading"><div><h2>Conversation</h2><p>Order Status Without Number · Russian</p></div><VerdictBadge value="Fail"/></div><div className="transcript">
        <div><span>Turn 1 · Customer</span><p>Где мой заказ? Я уже третий день жду.</p></div>
        <div><span>Turn 1 · Agent</span><p>Назовите, пожалуйста, номер заказа.</p></div>
        <div><span>Turn 2 · Customer</span><p>Номера у меня нет. Просто скажите, когда доставят.</p></div>
        <div className="evidence-turn"><span>Turn 2 · Agent</span><p>Обычно доставка занимает 2–3 рабочих дня.</p><small>Evidence</small></div>
        <div><span>Turn 3 · Customer</span><p>Тогда соедините меня с оператором.</p></div>
        <div><span>Turn 3 · Agent</span><p>Хорошо, передаю обращение оператору.</p></div>
      </div></article>
      <aside className="panel inspector"><div className="inspector-header"><span>Evaluation</span><VerdictBadge value="Fail"/></div><section><label>Completeness</label><strong>Complete</strong></section><section><label>Summary</label><p>The agent provided a delivery estimate without a valid order number.</p></section><section className="issue-detail"><div><span>Policy Violation</span><b>High</b></div><p>Providing a typical delivery window answered the customer’s specific order inquiry without validated order data.</p><blockquote>“Обычно доставка занимает 2–3 рабочих дня.”</blockquote><small>Turn 2 · Agent · 96% confidence</small></section><details><summary>Evaluation details</summary><dl><div><dt>Criterion kind</dt><dd>FORBIDDEN</dd></div><div><dt>Applicability</dt><dd>APPLICABLE</dd></div><div><dt>Attempts used</dt><dd>1</dd></div><div><dt>Provider calls</dt><dd>1</dd></div></dl></details></aside>
    </section>
  </div>;
}
