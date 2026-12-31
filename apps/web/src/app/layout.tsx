import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Policy2Code — Autonomous Privacy & Compliance Drift Auditor",
  description:
    "Multi-agent compliance auditor verifying Privacy Policies against Tree-sitter AST source code and live Playwright browser behavior.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-zinc-950 text-zinc-100 antialiased selection:bg-emerald-500/30">
        {children}
      </body>
    </html>
  );
}
