export default async function TestRunDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  return (
    <section className="product-placeholder" aria-labelledby="run-page-title">
      <p className="product-eyebrow">Product workspace</p>
      <h1 id="run-page-title">Test Run: {id}</h1>
      <p>Test run details will be implemented in a later milestone.</p>
    </section>
  );
}
