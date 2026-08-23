import Link from "next/link";

export default function MarketingPage() {
  return (
    <main className="marketing-page">
      <section className="marketing-intro" aria-labelledby="page-title">
        <p className="wordmark">eval</p>
        <h1 id="page-title">Reliability testing for voice AI agents.</h1>
        <p className="supporting-copy">A minimal marketing surface for the Eval product.</p>
        <Link className="marketing-link" href="/app">Open product workspace</Link>
      </section>
    </main>
  );
}
