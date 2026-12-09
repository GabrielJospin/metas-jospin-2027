"use client";

import React, { useState } from "react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Plus } from "lucide-react";
import { api, PLResponse } from "@/lib/api";
import { formatBRL, formatMonthShort, formatPct } from "@/lib/format";

interface Props {
  pl: PLResponse;
  year: number;
  onYearChange: (year: number) => void;
  onRefresh: () => Promise<void>;
}

export default function PLTab({ pl, year, onYearChange, onRefresh }: Props) {
  const [showEntryModal, setShowEntryModal] = useState(false);
  const [saving, setSaving] = useState(false);
  const [entryForm, setEntryForm] = useState({
    competence_month: `${year}-12-01`,
    pl_group: "CUSTO" as "RECEITA" | "CUSTO",
    pl_category: "Alimentação",
    amount_brl: "",
    notes: "",
  });

  const chartData = pl.monthly_summary.map((m) => ({
    month: formatMonthShort(m.competence_month),
    Receita: m.net_revenue,
    Custos: Math.abs(m.costs),
    EBITDA: m.ebitda,
  }));

  async function handleSaveEntry(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await api.upsertPLEntry({
        competence_month: entryForm.competence_month,
        pl_group: entryForm.pl_group,
        pl_category: entryForm.pl_category,
        amount_brl: Number(entryForm.amount_brl),
        notes: entryForm.notes || undefined,
      });
      setShowEntryModal(false);
      setEntryForm({ ...entryForm, amount_brl: "", notes: "" });
      await onRefresh();
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      {/* Header + Seletor de Ano */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {pl.available_years.map((y) => (
            <button
              key={y}
              onClick={() => onYearChange(y)}
              className={`px-3.5 py-1.5 rounded-lg text-sm font-medium transition ${
                year === y
                  ? "bg-indigo-600 text-white"
                  : "bg-surface-900 border border-slate-800 text-slate-300 hover:border-slate-700"
              }`}
            >
              {y}
            </button>
          ))}
        </div>
        <button
          onClick={() => setShowEntryModal(true)}
          className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-sm font-medium text-white transition"
        >
          <Plus className="w-4 h-4" />
          Lançar / Ajustar P&amp;L
        </button>
      </div>

      {/* KPIs P&L */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
          <div className="text-xs uppercase text-slate-400">Net-Revenue ({year})</div>
          <div className="mt-2 text-2xl font-bold text-emerald-400">
            {formatBRL(pl.totals.net_revenue)}
          </div>
        </div>
        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
          <div className="text-xs uppercase text-slate-400">Custos Totais ({year})</div>
          <div className="mt-2 text-2xl font-bold text-rose-400">
            {formatBRL(pl.totals.costs)}
          </div>
        </div>
        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
          <div className="text-xs uppercase text-slate-400">EBITDA ({year})</div>
          <div className="mt-2 text-2xl font-bold text-sky-400">
            {formatBRL(pl.totals.ebitda)}
          </div>
        </div>
        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
          <div className="text-xs uppercase text-slate-400">Margem EBITDA</div>
          <div className="mt-2 text-2xl font-bold text-white">
            {formatPct(pl.totals.ebitda_margin)}
          </div>
        </div>
      </div>

      {/* Gráfico Receita x Custos x EBITDA */}
      <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
        <h3 className="text-sm font-semibold text-slate-200 mb-4">
          Evolução Mensal — Receita vs Custos vs EBITDA ({year})
        </h3>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="month" stroke="#94a3b8" fontSize={12} />
              <YAxis
                stroke="#94a3b8"
                fontSize={12}
                tickFormatter={(v) => formatBRL(v, true)}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  border: "1px solid #334155",
                  borderRadius: "8px",
                }}
                formatter={(value: number) => formatBRL(value)}
              />
              <Legend />
              <Bar dataKey="Receita" fill="#10b981" radius={[4, 4, 0, 0]} />
              <Bar dataKey="Custos" fill="#f43f5e" radius={[4, 4, 0, 0]} />
              <Line
                type="monotone"
                dataKey="EBITDA"
                stroke="#38bdf8"
                strokeWidth={2.5}
                dot={{ r: 3 }}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Tabela DRE Completa */}
      <div className="rounded-xl bg-surface-900 border border-slate-800 overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">
            Demonstrativo de Resultados (P&amp;L Mensal — {year})
          </h3>
          <span className="text-xs text-slate-400">Valores em BRL (R$)</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-right border-collapse">
            <thead>
              <tr className="bg-surface-800/80 text-slate-400 border-b border-slate-800">
                <th className="text-left px-4 py-2.5 sticky left-0 bg-surface-800 min-w-[180px]">
                  Categoria
                </th>
                {pl.months.map((m) => (
                  <th key={m} className="px-3 py-2.5 whitespace-nowrap">
                    {formatMonthShort(m)}
                  </th>
                ))}
                <th className="px-3 py-2.5 font-semibold text-slate-200 whitespace-nowrap">
                  Total Anual
                </th>
                <th className="px-3 py-2.5 font-semibold text-slate-300 whitespace-nowrap">
                  Média Mensal
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              <tr className="bg-emerald-950/30">
                <td
                  colSpan={pl.months.length + 3}
                  className="text-left px-4 py-2 font-semibold text-emerald-400 uppercase tracking-wider"
                >
                  Receitas
                </td>
              </tr>
              {pl.revenues.map((row) => (
                <tr key={row.pl_category} className="hover:bg-slate-800/40">
                  <td className="text-left px-4 py-2 sticky left-0 bg-surface-900 text-slate-200">
                    {row.pl_category}
                  </td>
                  {pl.months.map((m) => (
                    <td key={m} className="px-3 py-2 text-slate-300 whitespace-nowrap">
                      {row.monthly[m] ? formatBRL(row.monthly[m]) : "—"}
                    </td>
                  ))}
                  <td className="px-3 py-2 font-semibold text-emerald-400 whitespace-nowrap">
                    {formatBRL(row.total_annual)}
                  </td>
                  <td className="px-3 py-2 text-slate-400 whitespace-nowrap">
                    {formatBRL(row.monthly_avg)}
                  </td>
                </tr>
              ))}
              <tr className="bg-slate-800/60 font-semibold">
                <td className="text-left px-4 py-2.5 sticky left-0 bg-slate-800 text-emerald-300">
                  Net-Revenue
                </td>
                {pl.monthly_summary.map((m) => (
                  <td key={m.competence_month} className="px-3 py-2.5 text-emerald-300 whitespace-nowrap">
                    {formatBRL(m.net_revenue)}
                  </td>
                ))}
                <td className="px-3 py-2.5 text-emerald-300 whitespace-nowrap">
                  {formatBRL(pl.totals.net_revenue)}
                </td>
                <td className="px-3 py-2.5 text-slate-300 whitespace-nowrap">
                  {formatBRL(pl.totals.net_revenue / Math.max(1, pl.months.length))}
                </td>
              </tr>

              <tr className="bg-rose-950/30">
                <td
                  colSpan={pl.months.length + 3}
                  className="text-left px-4 py-2 font-semibold text-rose-400 uppercase tracking-wider"
                >
                  Custos
                </td>
              </tr>
              {pl.costs.map((row) => (
                <tr key={row.pl_category} className="hover:bg-slate-800/40">
                  <td className="text-left px-4 py-2 sticky left-0 bg-surface-900 text-slate-200">
                    {row.pl_category}
                  </td>
                  {pl.months.map((m) => (
                    <td key={m} className="px-3 py-2 text-slate-300 whitespace-nowrap">
                      {row.monthly[m] ? formatBRL(row.monthly[m]) : "—"}
                    </td>
                  ))}
                  <td className="px-3 py-2 font-semibold text-rose-400 whitespace-nowrap">
                    {formatBRL(row.total_annual)}
                  </td>
                  <td className="px-3 py-2 text-slate-400 whitespace-nowrap">
                    {formatBRL(row.monthly_avg)}
                  </td>
                </tr>
              ))}
              <tr className="bg-slate-800/60 font-semibold">
                <td className="text-left px-4 py-2.5 sticky left-0 bg-slate-800 text-rose-300">
                  Costs
                </td>
                {pl.monthly_summary.map((m) => (
                  <td key={m.competence_month} className="px-3 py-2.5 text-rose-300 whitespace-nowrap">
                    {formatBRL(m.costs)}
                  </td>
                ))}
                <td className="px-3 py-2.5 text-rose-300 whitespace-nowrap">
                  {formatBRL(pl.totals.costs)}
                </td>
                <td className="px-3 py-2.5 text-slate-300 whitespace-nowrap">
                  {formatBRL(pl.totals.costs / Math.max(1, pl.months.length))}
                </td>
              </tr>

              <tr className="bg-sky-950/40 font-bold">
                <td className="text-left px-4 py-3 sticky left-0 bg-sky-950 text-sky-300">
                  EBITDA
                </td>
                {pl.monthly_summary.map((m) => (
                  <td
                    key={m.competence_month}
                    className={`px-3 py-3 whitespace-nowrap ${
                      m.ebitda >= 0 ? "text-sky-300" : "text-rose-400"
                    }`}
                  >
                    {formatBRL(m.ebitda)}
                  </td>
                ))}
                <td className="px-3 py-3 text-sky-300 whitespace-nowrap">
                  {formatBRL(pl.totals.ebitda)}
                </td>
                <td className="px-3 py-3 text-slate-200 whitespace-nowrap">
                  {formatBRL(pl.totals.ebitda / Math.max(1, pl.months.length))}
                </td>
              </tr>
              <tr className="bg-surface-900 font-medium text-slate-300">
                <td className="text-left px-4 py-2 sticky left-0 bg-surface-900">
                  Margem EBITDA
                </td>
                {pl.monthly_summary.map((m) => (
                  <td key={m.competence_month} className="px-3 py-2 whitespace-nowrap">
                    {formatPct(m.ebitda_margin)}
                  </td>
                ))}
                <td className="px-3 py-2 font-semibold text-white whitespace-nowrap">
                  {formatPct(pl.totals.ebitda_margin)}
                </td>
                <td className="px-3 py-2 text-slate-500">—</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      {/* Modal Lançamento P&L */}
      {showEntryModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form
            onSubmit={handleSaveEntry}
            className="w-full max-w-md rounded-2xl bg-surface-900 border border-slate-700 p-6 space-y-4"
          >
            <h2 className="text-lg font-semibold text-white">Lançamento / Ajuste de P&amp;L</h2>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Mês (YYYY-MM-01)</label>
                <input
                  required
                  value={entryForm.competence_month}
                  onChange={(e) =>
                    setEntryForm({ ...entryForm, competence_month: e.target.value })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Grupo</label>
                <select
                  value={entryForm.pl_group}
                  onChange={(e) =>
                    setEntryForm({
                      ...entryForm,
                      pl_group: e.target.value as "RECEITA" | "CUSTO",
                    })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                >
                  <option value="RECEITA">Receita</option>
                  <option value="CUSTO">Custo</option>
                </select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Categoria</label>
                <input
                  required
                  value={entryForm.pl_category}
                  onChange={(e) =>
                    setEntryForm({ ...entryForm, pl_category: e.target.value })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Valor (R$)</label>
                <input
                  type="number"
                  step="any"
                  required
                  value={entryForm.amount_brl}
                  onChange={(e) =>
                    setEntryForm({ ...entryForm, amount_brl: e.target.value })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowEntryModal(false)}
                className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-sm font-medium text-white"
              >
                {saving ? "Salvando..." : "Salvar"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
