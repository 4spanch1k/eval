import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import "./crm-dashboard.css";

export const metadata: Metadata = {
  title: "Eval",
  description: "Reliability testing for voice AI agents.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
