import Link from "next/link";
import type { ReactNode } from "react";

const navigation = [
  { href: "/app", label: "Overview" },
  { href: "/app/agents", label: "Agents" },
  { href: "/app/runs", label: "Test Runs" },
];

export default function ProductLayout({ children }: { children: ReactNode }) {
  return (
    <div className="product-shell">
      <aside className="product-sidebar">
        <Link className="product-brand" href="/app" aria-label="Eval product workspace">
          eval
        </Link>
        <nav aria-label="Product navigation">
          {navigation.map((item) => (
            <Link className="product-nav-link" href={item.href} key={item.href}>
              {item.label}
            </Link>
          ))}
        </nav>
      </aside>
      <main className="product-main">{children}</main>
    </div>
  );
}
