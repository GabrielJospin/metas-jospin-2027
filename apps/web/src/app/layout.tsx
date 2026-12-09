import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Metas Jospin — Cockpit Pessoal & Financeiro",
  description:
    "Acompanhamento multi-ano de Metas, P&L Mensal, Balanço Patrimonial dinâmico, Saúde e Estudos.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="pt-BR">
      <body className="min-h-screen bg-surface-950 text-slate-100">{children}</body>
    </html>
  );
}
