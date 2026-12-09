"use client";

import React, { useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CalendarCheck, FolderPlus, Layers, Plus } from "lucide-react";
import { api, BalanceSheetResponse } from "@/lib/api";
import { formatBRL, formatCurrency, formatMonthShort, formatPct } from "@/lib/format";

interface Props {
  bs: BalanceSheetResponse;
  onRefresh: () => Promise<void>;
}

const COLOR_PRESETS = [
  "#10b981",
  "#3b82f6",
  "#f59e0b",
  "#8b5cf6",
  "#ec4899",
  "#14b8a6",
  "#ef4444",
];

export default function BalanceSheetTab({ bs, onRefresh }: Props) {
  const [showGroupModal, setShowGroupModal] = useState(false);
  const [showAccountModal, setShowAccountModal] = useState(false);
  const [showSnapshotModal, setShowSnapshotModal] = useState(false);
  const [saving, setSaving] = useState(false);

  const [groupForm, setGroupForm] = useState({
    group_name: "",
    nature: "ATIVO" as "ATIVO" | "PASSIVO",
    default_currency: "BRL" as "BRL" | "USD" | "EUR",
    color_hex: "#8b5cf6",
  });

  const [accountForm, setAccountForm] = useState({
    group_id: bs.groups[0]?.group_id || "ativos_nacionais",
    account_name: "",
    institution: "Corretora Principal",
    currency: "BRL" as "BRL" | "USD" | "EUR",
  });

  const latestMonth = bs.months[bs.months.length - 1] || "2026-11-01";
  const [snapshotMonth, setSnapshotMonth] = useState("2026-12-01");
  const [fxUsd, setFxUsd] = useState(String(bs.latest?.fx_usd_brl || 5.57));
  const [fxEur, setFxEur] = useState("6.00");
  const [snapshotValues, setSnapshotValues] = useState<Record<string, string>>(() => {
    const init: Record<string, string> = {};
    for (const g of bs.groups) {
      for (const a of g.accounts) {
        init[a.account_id] = String(a.monthly[latestMonth]?.original ?? 0);
      }
    }
    return init;
  });

  const assetGroups = bs.groups.filter((g) => g.nature === "ATIVO");
  const chartData = bs.monthly_summary.map((m) => {
    const row: Record<string, string | number> = {
      month: formatMonthShort(m.competence_month),
      "Patrimônio Líquido": m.net_worth_brl,
      Passivos: m.total_liabilities_brl,
    };
    for (const g of assetGroups) {
      row[g.group_name] = g.subtotals[m.competence_month]?.brl ?? 0;
    }
    return row;
  });

  async function handleCreateGroup(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await api.createAssetGroup(groupForm);
      setShowGroupModal(false);
      setGroupForm({
        group_name: "",
        nature: "ATIVO",
        default_currency: "BRL",
        color_hex: "#8b5cf6",
      });
      await onRefresh();
    } finally {
      setSaving(false);
    }
  }

  async function handleCreateAccount(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await api.createBalanceAccount(accountForm);
      setShowAccountModal(false);
      setAccountForm({ ...accountForm, account_name: "" });
      await onRefresh();
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveSnapshot(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      const entries = bs.groups.flatMap((g) =>
        g.accounts.map((a) => ({
          account_id: a.account_id,
          amount_original: Number(snapshotValues[a.account_id] || 0),
        }))
      );
      await api.upsertBalanceSnapshots({
        competence_month: snapshotMonth,
        fx_usd_brl: Number(fxUsd),
        fx_eur_brl: Number(fxEur),
        entries,
      });
      setShowSnapshotModal(false);
      await onRefresh();
    } finally {
      setSaving(false);
    }
  }

  const latest = bs.latest;

  return (
    <div className="space-y-6">
      {/* Barra de Ações Dinâmicas */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-white">
            Balanço Patrimonial Dinâmico
          </h2>
          <p className="text-xs text-slate-400">
            Conversão USD → BRL corrigida automaticamente. Crie novos grupos de ativos ou contas a qualquer momento.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setShowGroupModal(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3.5 py-2 text-xs font-medium text-white transition"
          >
            <FolderPlus className="w-4 h-4" />
            Novo Grupo de Ativos
          </button>
          <button
            onClick={() => {
              setAccountForm({
                ...accountForm,
                group_id: bs.groups[0]?.group_id || "ativos_nacionais",
              });
              setShowAccountModal(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg bg-surface-800 hover:bg-slate-700 border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-200 transition"
          >
            <Plus className="w-4 h-4" />
            Nova Conta
          </button>
          <button
            onClick={() => setShowSnapshotModal(true)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3.5 py-2 text-xs font-medium text-white transition"
          >
            <CalendarCheck className="w-4 h-4" />
            Fechamento Mensal
          </button>
        </div>
      </div>

      {/* KPIs Patrimoniais */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
          <div className="text-xs uppercase text-slate-400">Patrimônio Líquido</div>
          <div className="mt-2 text-2xl font-bold text-emerald-400">
            {formatBRL(latest?.net_worth_brl)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Mês ref.: {latest ? formatMonthShort(latest.competence_month) : "—"}
          </div>
        </div>
        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
          <div className="text-xs uppercase text-slate-400">Total de Ativos</div>
          <div className="mt-2 text-2xl font-bold text-white">
            {formatBRL(latest?.total_assets_brl)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {assetGroups.length} grupos ativos
          </div>
        </div>
        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
          <div className="text-xs uppercase text-slate-400">Total de Passivos</div>
          <div className="mt-2 text-2xl font-bold text-rose-400">
            {formatBRL(latest?.total_liabilities_brl)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Solvência: {latest?.solvency_ratio ? `${latest.solvency_ratio.toFixed(2)}x` : "Sem dívidas"}
          </div>
        </div>
        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
          <div className="text-xs uppercase text-slate-400">ROE 12m / Dólar Ref.</div>
          <div className="mt-2 text-2xl font-bold text-sky-400">
            {formatPct(latest?.roe_12m)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            USD: {latest?.fx_usd_brl ? formatBRL(latest.fx_usd_brl) : "—"}
          </div>
        </div>
      </div>

      {/* Gráfico Composição Dinâmica por Grupo de Ativos */}
      <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-semibold text-slate-200 flex items-center gap-2">
            <Layers className="w-4 h-4 text-emerald-400" />
            Evolução Patrimonial por Grupo de Ativos (R$)
          </h3>
        </div>
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData}>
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
              {assetGroups.map((g) => (
                <Area
                  key={g.group_id}
                  type="monotone"
                  dataKey={g.group_name}
                  stackId="1"
                  stroke={g.color_hex}
                  fill={g.color_hex}
                  fillOpacity={0.35}
                />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Tabela Completa de Grupos e Contas */}
      <div className="rounded-xl bg-surface-900 border border-slate-800 overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-800 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">
            Detalhamento por Grupo de Ativos e Passivos
          </h3>
          <span className="text-xs text-slate-400">Subtotais sempre consolidados em BRL</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-right border-collapse">
            <thead>
              <tr className="bg-surface-800/80 text-slate-400 border-b border-slate-800">
                <th className="text-left px-4 py-2.5 sticky left-0 bg-surface-800 min-w-[220px]">
                  Grupo / Conta
                </th>
                <th className="text-center px-2 py-2.5">Moeda</th>
                {bs.months.map((m) => (
                  <th key={m} className="px-3 py-2.5 whitespace-nowrap">
                    {formatMonthShort(m)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {bs.groups.map((g) => (
                <React.Fragment key={g.group_id}>
                  <tr className="bg-slate-800/50">
                    <td
                      colSpan={bs.months.length + 2}
                      className="text-left px-4 py-2 font-semibold text-slate-100"
                    >
                      <span className="inline-flex items-center gap-2">
                        <span
                          className="w-2.5 h-2.5 rounded-full"
                          style={{ backgroundColor: g.color_hex }}
                        />
                        {g.group_name}
                        <span className="text-[10px] uppercase px-1.5 py-0.5 rounded bg-slate-900 text-slate-400">
                          {g.nature}
                        </span>
                      </span>
                    </td>
                  </tr>

                  {g.accounts.length === 0 ? (
                    <tr>
                      <td
                        colSpan={bs.months.length + 2}
                        className="text-left px-6 py-2 text-slate-500 italic"
                      >
                        Nenhuma conta cadastrada neste grupo ainda. Clique em &quot;+ Nova Conta&quot;.
                      </td>
                    </tr>
                  ) : (
                    g.accounts.map((acc) => (
                      <tr key={acc.account_id} className="hover:bg-slate-800/30">
                        <td className="text-left px-6 py-2 sticky left-0 bg-surface-900 text-slate-300">
                          {acc.account_name}
                          {acc.institution && (
                            <span className="ml-2 text-[10px] text-slate-500">
                              ({acc.institution})
                            </span>
                          )}
                        </td>
                        <td className="text-center px-2 py-2 text-slate-500">
                          {acc.currency}
                        </td>
                        {bs.months.map((m) => {
                          const cell = acc.monthly[m];
                          return (
                            <td key={m} className="px-3 py-2 text-slate-300 whitespace-nowrap">
                              {cell && cell.original !== 0
                                ? formatCurrency(cell.original, acc.currency)
                                : "—"}
                            </td>
                          );
                        })}
                      </tr>
                    ))
                  )}

                  <tr className="bg-slate-900/90 font-semibold">
                    <td className="text-left px-4 py-2 sticky left-0 bg-slate-900 text-slate-200">
                      Subtotal — {g.group_name} (R$)
                    </td>
                    <td className="text-center px-2 py-2 text-slate-500">BRL</td>
                    {bs.months.map((m) => (
                      <td
                        key={m}
                        className={`px-3 py-2 whitespace-nowrap ${
                          g.nature === "PASSIVO" ? "text-rose-400" : "text-emerald-300"
                        }`}
                      >
                        {formatBRL(g.subtotals[m]?.brl ?? 0)}
                      </td>
                    ))}
                  </tr>
                </React.Fragment>
              ))}

              {/* Consolidado */}
              <tr className="bg-emerald-950/40 font-bold">
                <td className="text-left px-4 py-3 sticky left-0 bg-emerald-950 text-emerald-300">
                  PATRIMÔNIO LÍQUIDO (R$)
                </td>
                <td className="text-center px-2 py-3 text-emerald-400">BRL</td>
                {bs.monthly_summary.map((m) => (
                  <td key={m.competence_month} className="px-3 py-3 text-emerald-300 whitespace-nowrap">
                    {formatBRL(m.net_worth_brl)}
                  </td>
                ))}
              </tr>
              <tr className="bg-surface-900 text-slate-300">
                <td className="text-left px-4 py-2 sticky left-0 bg-surface-900">
                  Evolução Mensal (%)
                </td>
                <td className="text-center px-2 py-2 text-slate-500">%</td>
                {bs.monthly_summary.map((m) => (
                  <td
                    key={m.competence_month}
                    className={`px-3 py-2 whitespace-nowrap ${
                      m.monthly_delta_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {formatPct(m.monthly_delta_pct)}
                  </td>
                ))}
              </tr>
              <tr className="bg-surface-900 text-slate-300">
                <td className="text-left px-4 py-2 sticky left-0 bg-surface-900">
                  Solvência (Ativos / Passivos)
                </td>
                <td className="text-center px-2 py-2 text-slate-500">x</td>
                {bs.monthly_summary.map((m) => (
                  <td key={m.competence_month} className="px-3 py-2 whitespace-nowrap">
                    {m.solvency_ratio ? `${m.solvency_ratio.toFixed(2)}x` : "—"}
                  </td>
                ))}
              </tr>
              <tr className="bg-surface-900 text-slate-300">
                <td className="text-left px-4 py-2 sticky left-0 bg-surface-900">
                  COSTS / PAT (12m)
                </td>
                <td className="text-center px-2 py-2 text-slate-500">%</td>
                {bs.monthly_summary.map((m) => (
                  <td key={m.competence_month} className="px-3 py-2 whitespace-nowrap">
                    {formatPct(m.costs_to_pat_12m)}
                  </td>
                ))}
              </tr>
              <tr className="bg-surface-900 text-slate-300">
                <td className="text-left px-4 py-2 sticky left-0 bg-surface-900">
                  ROE (12m)
                </td>
                <td className="text-center px-2 py-2 text-slate-500">%</td>
                {bs.monthly_summary.map((m) => (
                  <td key={m.competence_month} className="px-3 py-2 whitespace-nowrap text-sky-400">
                    {formatPct(m.roe_12m)}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      {/* Modal Novo Grupo de Ativos */}
      {showGroupModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form
            onSubmit={handleCreateGroup}
            className="w-full max-w-md rounded-2xl bg-surface-900 border border-slate-700 p-6 space-y-4"
          >
            <h2 className="text-lg font-semibold text-white">Novo Grupo de Ativos / Passivos</h2>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Nome do Grupo</label>
              <input
                required
                value={groupForm.group_name}
                onChange={(e) => setGroupForm({ ...groupForm, group_name: e.target.value })}
                placeholder="Ex: Criptoativos, Reserva de Emergência, FIIs..."
                className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Natureza</label>
                <select
                  value={groupForm.nature}
                  onChange={(e) =>
                    setGroupForm({
                      ...groupForm,
                      nature: e.target.value as "ATIVO" | "PASSIVO",
                    })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                >
                  <option value="ATIVO">Ativo (+)</option>
                  <option value="PASSIVO">Passivo (-)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Moeda Padrão</label>
                <select
                  value={groupForm.default_currency}
                  onChange={(e) =>
                    setGroupForm({
                      ...groupForm,
                      default_currency: e.target.value as "BRL" | "USD" | "EUR",
                    })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                >
                  <option value="BRL">BRL (R$)</option>
                  <option value="USD">USD ($)</option>
                  <option value="EUR">EUR (€)</option>
                </select>
              </div>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1.5">Cor no Gráfico</label>
              <div className="flex items-center gap-2">
                {COLOR_PRESETS.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => setGroupForm({ ...groupForm, color_hex: c })}
                    className={`w-7 h-7 rounded-full border-2 ${
                      groupForm.color_hex === c ? "border-white scale-110" : "border-transparent"
                    }`}
                    style={{ backgroundColor: c }}
                  />
                ))}
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowGroupModal(false)}
                className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-sm font-medium text-white"
              >
                {saving ? "Criando..." : "Criar Grupo"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Modal Nova Conta */}
      {showAccountModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form
            onSubmit={handleCreateAccount}
            className="w-full max-w-md rounded-2xl bg-surface-900 border border-slate-700 p-6 space-y-4"
          >
            <h2 className="text-lg font-semibold text-white">Nova Conta Patrimonial</h2>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Grupo</label>
              <select
                value={accountForm.group_id}
                onChange={(e) => setAccountForm({ ...accountForm, group_id: e.target.value })}
                className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
              >
                {bs.groups.map((g) => (
                  <option key={g.group_id} value={g.group_id}>
                    {g.group_name} ({g.nature})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Nome da Conta / Ativo</label>
              <input
                required
                value={accountForm.account_name}
                onChange={(e) =>
                  setAccountForm({ ...accountForm, account_name: e.target.value })
                }
                placeholder="Ex: Bitcoin, LCI/LCA, ETF S&P 500..."
                className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Corretora / Instituição</label>
                <input
                  value={accountForm.institution}
                  onChange={(e) =>
                    setAccountForm({ ...accountForm, institution: e.target.value })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Moeda</label>
                <select
                  value={accountForm.currency}
                  onChange={(e) =>
                    setAccountForm({
                      ...accountForm,
                      currency: e.target.value as "BRL" | "USD" | "EUR",
                    })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                >
                  <option value="BRL">BRL</option>
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                </select>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowAccountModal(false)}
                className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-sm font-medium text-white"
              >
                {saving ? "Salvando..." : "Adicionar Conta"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Modal Fechamento Mensal */}
      {showSnapshotModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form
            onSubmit={handleSaveSnapshot}
            className="w-full max-w-2xl max-h-[85vh] overflow-y-auto rounded-2xl bg-surface-900 border border-slate-700 p-6 space-y-4"
          >
            <h2 className="text-lg font-semibold text-white">Fechamento Mensal de Patrimônio</h2>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Mês (YYYY-MM-01)</label>
                <input
                  required
                  value={snapshotMonth}
                  onChange={(e) => setSnapshotMonth(e.target.value)}
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Dólar (USD → BRL)</label>
                <input
                  type="number"
                  step="0.01"
                  required
                  value={fxUsd}
                  onChange={(e) => setFxUsd(e.target.value)}
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Euro (EUR → BRL)</label>
                <input
                  type="number"
                  step="0.01"
                  required
                  value={fxEur}
                  onChange={(e) => setFxEur(e.target.value)}
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
            </div>

            <div className="space-y-4 pt-2">
              {bs.groups.map((g) => (
                <div key={g.group_id} className="rounded-xl bg-surface-950/70 border border-slate-800 p-4">
                  <div className="text-xs font-semibold text-slate-200 mb-3 flex items-center gap-2">
                    <span
                      className="w-2 h-2 rounded-full"
                      style={{ backgroundColor: g.color_hex }}
                    />
                    {g.group_name} ({g.nature})
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {g.accounts.map((acc) => (
                      <div key={acc.account_id}>
                        <label className="block text-[11px] text-slate-400 mb-1">
                          {acc.account_name} ({acc.currency})
                        </label>
                        <input
                          type="number"
                          step="any"
                          value={snapshotValues[acc.account_id] ?? "0"}
                          onChange={(e) =>
                            setSnapshotValues({
                              ...snapshotValues,
                              [acc.account_id]: e.target.value,
                            })
                          }
                          className="w-full rounded-lg bg-surface-900 border border-slate-700 px-3 py-1.5 text-sm text-white"
                        />
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowSnapshotModal(false)}
                className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-sm font-medium text-white"
              >
                {saving ? "Salvando..." : "Salvar Fechamento"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
