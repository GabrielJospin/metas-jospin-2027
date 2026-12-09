"use client";

import React, { useState } from "react";
import {
  Activity,
  BookOpen,
  CheckCircle2,
  Compass,
  Plus,
  Sparkles,
  Target,
  Trash2,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { api, DashboardOverview, Goal, GoalCategory, PeriodType } from "@/lib/api";
import { formatBRL, formatPct } from "@/lib/format";

interface Props {
  overview: DashboardOverview;
  onRefresh: () => Promise<void>;
  initialCategoryFilter?: GoalCategory | "ALL";
}

const CATEGORY_META: Record<
  GoalCategory,
  { label: string; color: string; bg: string; icon: React.ReactNode }
> = {
  FINANCEIRO: {
    label: "Financeiro",
    color: "text-emerald-400",
    bg: "bg-emerald-500/10 border-emerald-500/30",
    icon: <Wallet className="w-4 h-4 text-emerald-400" />,
  },
  SAUDE: {
    label: "Saúde",
    color: "text-rose-400",
    bg: "bg-rose-500/10 border-rose-500/30",
    icon: <Activity className="w-4 h-4 text-rose-400" />,
  },
  ESTUDO: {
    label: "Estudos",
    color: "text-sky-400",
    bg: "bg-sky-500/10 border-sky-500/30",
    icon: <BookOpen className="w-4 h-4 text-sky-400" />,
  },
  OUTROS: {
    label: "Outros",
    color: "text-amber-400",
    bg: "bg-amber-500/10 border-amber-500/30",
    icon: <Compass className="w-4 h-4 text-amber-400" />,
  },
};

export default function OverviewTab({
  overview,
  onRefresh,
  initialCategoryFilter = "ALL",
}: Props) {
  const [catFilter, setCatFilter] = useState<GoalCategory | "ALL">(initialCategoryFilter);
  const [periodFilter, setPeriodFilter] = useState<PeriodType | "ALL">("ALL");
  const [showAllYears, setShowAllYears] = useState(false);
  const [showNewGoal, setShowNewGoal] = useState(false);
  const [checkinGoal, setCheckinGoal] = useState<Goal | null>(null);
  const [saving, setSaving] = useState(false);

  const selectedYear = overview.selected_year;

  const [newGoal, setNewGoal] = useState({
    title: "",
    category: "FINANCEIRO" as GoalCategory,
    period_type: "ANUAL" as PeriodType,
    start_date: `${selectedYear}-01-01`,
    end_date: `${selectedYear}-12-31`,
    target_value: 10,
    current_value: 0,
    unit: "unidades",
    direction: "higher_is_better" as "higher_is_better" | "lower_is_better" | "stay_under",
    notes: "",
  });

  const [checkinForm, setCheckinForm] = useState({
    checkin_date: new Date().toISOString().slice(0, 10),
    mode: "delta" as "delta" | "absolute",
    value: "1",
    title: "",
    notes: "",
  });

  const sourceGoals = showAllYears ? overview.all_goals : overview.goals;
  const filteredGoals = sourceGoals.filter((g) => {
    if (catFilter !== "ALL" && g.category !== catFilter) return false;
    if (periodFilter !== "ALL" && g.period_type !== periodFilter) return false;
    return true;
  });

  async function handleCreateGoal(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      await api.createGoal({
        ...newGoal,
        metric_type: "manual_checkin",
        metric_key: null,
        notes: newGoal.notes || null,
      });
      setShowNewGoal(false);
      setNewGoal({ ...newGoal, title: "", notes: "" });
      await onRefresh();
    } finally {
      setSaving(false);
    }
  }

  async function handleCheckin(e: React.FormEvent) {
    e.preventDefault();
    if (!checkinGoal) return;
    setSaving(true);
    try {
      const numericVal = Number(checkinForm.value);
      await api.addCheckin(checkinGoal.goal_id, {
        checkin_date: checkinForm.checkin_date,
        value_delta: checkinForm.mode === "delta" ? numericVal : undefined,
        value_absolute: checkinForm.mode === "absolute" ? numericVal : undefined,
        title: checkinForm.title || undefined,
        notes: checkinForm.notes || undefined,
      });
      setCheckinGoal(null);
      setCheckinForm({ ...checkinForm, title: "", notes: "" });
      await onRefresh();
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(goalId: string) {
    if (!confirm("Remover esta meta?")) return;
    await api.deleteGoal(goalId);
    await onRefresh();
  }

  const latestBS = overview.latest_balance_sheet;
  const overallProgressPct =
    sourceGoals.length > 0
      ? Math.round(
          (sourceGoals.reduce((acc, g) => acc + g.progress_pct, 0) / sourceGoals.length) * 10
        ) / 10
      : 0;
  const achievedCount = sourceGoals.filter((g) => g.achieved).length;

  return (
    <div className="space-y-6">
      {/* Linha 1 — KPIs Executivos */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl bg-gradient-to-br from-indigo-950/70 via-surface-900 to-emerald-950/40 border border-indigo-500/40 p-5">
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-indigo-300 font-medium">
            <span>Atingimento Geral ({showAllYears ? "Todos" : selectedYear})</span>
            <Sparkles className="w-4 h-4 text-indigo-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {formatPct(overallProgressPct)}
          </div>
          <div className="mt-2 h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-emerald-400 transition-all"
              style={{ width: `${Math.min(100, overallProgressPct)}%` }}
            />
          </div>
          <div className="mt-1.5 text-xs text-slate-400">
            Média consolidada de {sourceGoals.length} meta(s)
          </div>
        </div>

        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-slate-400">
            <span>Patrimônio Líquido</span>
            <Wallet className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {formatBRL(latestBS?.net_worth_brl)}
          </div>
          <div className="mt-1 text-xs text-emerald-400">
            {latestBS
              ? `${latestBS.monthly_delta_brl >= 0 ? "+" : ""}${formatBRL(latestBS.monthly_delta_brl)} (${formatPct(latestBS.monthly_delta_pct)}) no último mês`
              : "Sem fechamento"}
          </div>
        </div>

        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-slate-400">
            <span>EBITDA Acumulado ({selectedYear})</span>
            <TrendingUp className="w-4 h-4 text-sky-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {formatBRL(overview.pl_totals.ebitda)}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Margem EBITDA:{" "}
            <span className="text-sky-400 font-medium">
              {formatPct(overview.pl_totals.ebitda_margin)}
            </span>
          </div>
        </div>

        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5">
          <div className="flex items-center justify-between text-xs uppercase tracking-wider text-slate-400">
            <span>Metas {showAllYears ? "(Todos os anos)" : selectedYear}</span>
            <Target className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {achievedCount} <span className="text-base font-normal text-slate-400">/ {sourceGoals.length}</span>
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {achievedCount} já atingida(s)
          </div>
        </div>
      </div>

      {/* Linha 2 — Atingimento por Grupo de Meta */}
      <div className="space-y-2">
        <div className="text-xs uppercase tracking-wider text-slate-400 font-medium">
          Atingimento por Grupo de Meta
        </div>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {(Object.keys(CATEGORY_META) as GoalCategory[]).map((cat) => {
          const meta = CATEGORY_META[cat];
          const stat = overview.pillars[cat];
          const active = catFilter === cat;
          return (
            <button
              key={cat}
              onClick={() => setCatFilter(active ? "ALL" : cat)}
              className={`text-left rounded-xl border p-4 transition ${
                active
                  ? `${meta.bg} ring-1 ring-white/20`
                  : "bg-surface-900 border-slate-800 hover:border-slate-700"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-sm font-medium text-slate-200">
                  {meta.icon}
                  {meta.label}
                </span>
                <span className="text-xs text-slate-400">{stat.count} metas</span>
              </div>
              <div className="mt-3 flex items-baseline justify-between">
                <span className={`text-xl font-bold ${meta.color}`}>
                  {formatPct(stat.avg_progress_pct)}
                </span>
                <span className="text-xs text-slate-500">média</span>
              </div>
              <div className="mt-2 h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full rounded-full bg-emerald-500 transition-all"
                  style={{ width: `${Math.min(100, stat.avg_progress_pct)}%` }}
                />
              </div>
            </button>
          );
        })}
        </div>
      </div>

      {/* Barra de filtros + Nova Meta */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {(["ALL", "ANUAL", "TRIMESTRAL", "CUSTOM"] as const).map((p) => (
            <button
              key={p}
              onClick={() => setPeriodFilter(p)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
                periodFilter === p
                  ? "bg-indigo-600 text-white"
                  : "bg-surface-900 border border-slate-800 text-slate-300 hover:border-slate-700"
              }`}
            >
              {p === "ALL" ? "Todos os períodos" : p}
            </button>
          ))}
          <button
            onClick={() => setShowAllYears((v) => !v)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
              showAllYears
                ? "bg-amber-600 text-white"
                : "bg-surface-900 border border-slate-800 text-slate-300 hover:border-slate-700"
            }`}
          >
            {showAllYears ? "Mostrando: Todos os anos" : `Somente ${selectedYear}`}
          </button>
          {catFilter !== "ALL" && (
            <button
              onClick={() => setCatFilter("ALL")}
              className="px-3 py-1.5 rounded-lg text-xs text-slate-400 hover:text-white"
            >
              Limpar pilar ({CATEGORY_META[catFilter].label}) ×
            </button>
          )}
        </div>

        <button
          onClick={() => {
            setNewGoal((prev) => ({
              ...prev,
              start_date: `${selectedYear}-01-01`,
              end_date: `${selectedYear}-12-31`,
            }));
            setShowNewGoal(true);
          }}
          className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-sm font-medium text-white transition"
        >
          <Plus className="w-4 h-4" />
          Nova Meta ({selectedYear})
        </button>
      </div>

      {/* Grid de Metas */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {filteredGoals.map((goal) => {
          const meta = CATEGORY_META[goal.category];
          const isCap = goal.direction === "stay_under";
          const usagePct = goal.usage_pct ?? 0;
          const formatVal = (v: number) =>
            goal.unit === "BRL" ? formatBRL(v) : `${v} ${goal.unit}`;

          const barWidth = isCap
            ? Math.min(100, usagePct)
            : Math.min(100, goal.progress_pct);
          const barColor = isCap
            ? !goal.achieved
              ? "bg-rose-500"
              : usagePct >= 85
              ? "bg-amber-400"
              : "bg-emerald-400"
            : goal.achieved
            ? "bg-emerald-400"
            : "bg-indigo-500";

          return (
            <div
              key={goal.goal_id}
              className={`rounded-xl bg-surface-900 border p-5 flex flex-col justify-between gap-4 ${
                isCap && !goal.achieved ? "border-rose-500/50" : "border-slate-800"
              }`}
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${meta.bg} ${meta.color}`}
                    >
                      {meta.icon}
                      {meta.label}
                    </span>
                    {isCap && (
                      <span className="rounded-full bg-amber-500/10 border border-amber-500/30 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                        Teto (≤)
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-400">
                      {goal.period_type}
                    </span>
                    <button
                      onClick={() => handleDelete(goal.goal_id)}
                      className="text-slate-500 hover:text-rose-400 transition"
                      title="Excluir meta"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                <h3 className="mt-3 text-base font-semibold text-white">
                  {goal.title}
                </h3>
                {goal.notes && (
                  <p className="mt-1 text-xs text-slate-400">{goal.notes}</p>
                )}

                <div className="mt-4">
                  <div className="flex items-baseline justify-between text-xs mb-1.5">
                    <span className="text-slate-300 font-medium">
                      {isCap ? "Usado" : "Atual"}: {formatVal(goal.current_value)}
                    </span>
                    <span className="text-slate-400">
                      {isCap ? "Teto" : "Alvo"}: {formatVal(goal.target_value)}
                    </span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all ${barColor}`}
                      style={{ width: `${barWidth}%` }}
                    />
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-xs">
                    <span
                      className={`font-semibold ${
                        isCap && !goal.achieved ? "text-rose-400" : "text-slate-200"
                      }`}
                    >
                      {isCap
                        ? `${formatPct(usagePct)} do teto`
                        : formatPct(goal.progress_pct)}
                    </span>
                    <span
                      className={
                        isCap && !goal.achieved ? "text-rose-400 font-medium" : "text-slate-500"
                      }
                    >
                      {isCap
                        ? goal.achieved
                          ? `Restam ${formatVal(Math.abs(goal.remaining))}`
                          : `Estourou ${formatVal(Math.abs(goal.remaining))}!`
                        : goal.achieved
                        ? "Meta atingida!"
                        : `Faltam ${formatVal(Math.abs(goal.remaining))}`}
                    </span>
                  </div>

                  {isCap && (
                    <div className="mt-3 rounded-lg bg-slate-950/70 border border-slate-800 px-2.5 py-2 text-[11px] text-slate-400 leading-snug">
                      <span className="text-amber-300 font-medium">Regra do teto:</span>{" "}
                      ficar abaixo do limite conta como{" "}
                      <span className="text-slate-200 font-medium">100%</span> no consolidado
                      do pilar ({formatPct(goal.progress_pct)} atual); ultrapassar reduz a
                      média proporcionalmente ao estouro.
                    </div>
                  )}
                </div>
              </div>

              <div className="flex items-center justify-between pt-3 border-t border-slate-800/80">
                <span className="text-[11px] text-slate-500">
                  {goal.start_date} → {goal.end_date}
                </span>
                <button
                  onClick={() => {
                    setCheckinGoal(goal);
                    setCheckinForm({
                      checkin_date: new Date().toISOString().slice(0, 10),
                      mode: goal.direction === "lower_is_better" ? "absolute" : "delta",
                      value: goal.direction === "lower_is_better" ? String(goal.current_value) : "1",
                      title: "",
                      notes: "",
                    });
                  }}
                  className="inline-flex items-center gap-1 rounded-lg bg-slate-800 hover:bg-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 transition"
                >
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                  Registrar Check-in
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Modal Nova Meta */}
      {showNewGoal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form
            onSubmit={handleCreateGoal}
            className="w-full max-w-lg rounded-2xl bg-surface-900 border border-slate-700 p-6 space-y-4"
          >
            <h2 className="text-lg font-semibold text-white">Nova Meta ({selectedYear})</h2>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Título</label>
              <input
                required
                value={newGoal.title}
                onChange={(e) => setNewGoal({ ...newGoal, title: e.target.value })}
                placeholder="Ex: Ler 12 livros de finanças e liderança"
                className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Pilar</label>
                <select
                  value={newGoal.category}
                  onChange={(e) =>
                    setNewGoal({ ...newGoal, category: e.target.value as GoalCategory })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                >
                  <option value="FINANCEIRO">Financeiro</option>
                  <option value="SAUDE">Saúde</option>
                  <option value="ESTUDO">Estudos</option>
                  <option value="OUTROS">Outros</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Período</label>
                <select
                  value={newGoal.period_type}
                  onChange={(e) =>
                    setNewGoal({ ...newGoal, period_type: e.target.value as PeriodType })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                >
                  <option value="ANUAL">Anual</option>
                  <option value="TRIMESTRAL">Trimestral</option>
                  <option value="CUSTOM">Customizado</option>
                </select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Início</label>
                <input
                  type="date"
                  value={newGoal.start_date}
                  onChange={(e) => setNewGoal({ ...newGoal, start_date: e.target.value })}
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Fim</label>
                <input
                  type="date"
                  value={newGoal.end_date}
                  onChange={(e) => setNewGoal({ ...newGoal, end_date: e.target.value })}
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Valor Alvo</label>
                <input
                  type="number"
                  step="any"
                  required
                  value={newGoal.target_value}
                  onChange={(e) =>
                    setNewGoal({ ...newGoal, target_value: Number(e.target.value) })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Valor Inicial</label>
                <input
                  type="number"
                  step="any"
                  value={newGoal.current_value}
                  onChange={(e) =>
                    setNewGoal({ ...newGoal, current_value: Number(e.target.value) })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Unidade</label>
                <input
                  required
                  value={newGoal.unit}
                  onChange={(e) => setNewGoal({ ...newGoal, unit: e.target.value })}
                  placeholder="BRL, kg, livros"
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Tipo de Meta</label>
              <select
                value={newGoal.direction}
                onChange={(e) =>
                  setNewGoal({
                    ...newGoal,
                    direction: e.target.value as "higher_is_better" | "lower_is_better" | "stay_under",
                  })
                }
                className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
              >
                <option value="higher_is_better">Alcançar no mínimo (≥ alvo)</option>
                <option value="stay_under">Não ultrapassar / Teto (≤ limite)</option>
                <option value="lower_is_better">Reduzir até (ex.: peso corporal)</option>
              </select>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowNewGoal(false)}
                className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                {saving ? "Salvando..." : "Criar Meta"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Modal Check-in */}
      {checkinGoal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form
            onSubmit={handleCheckin}
            className="w-full max-w-md rounded-2xl bg-surface-900 border border-slate-700 p-6 space-y-4"
          >
            <h2 className="text-lg font-semibold text-white">
              Check-in: {checkinGoal.title}
            </h2>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Tipo</label>
                <select
                  value={checkinForm.mode}
                  onChange={(e) =>
                    setCheckinForm({
                      ...checkinForm,
                      mode: e.target.value as "delta" | "absolute",
                    })
                  }
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                >
                  <option value="delta">Somar incremento (+)</option>
                  <option value="absolute">Definir valor atual (=)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">
                  Valor ({checkinGoal.unit})
                </label>
                <input
                  type="number"
                  step="any"
                  required
                  value={checkinForm.value}
                  onChange={(e) => setCheckinForm({ ...checkinForm, value: e.target.value })}
                  className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
                />
              </div>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">
                Descrição (opcional)
              </label>
              <input
                value={checkinForm.title}
                onChange={(e) => setCheckinForm({ ...checkinForm, title: e.target.value })}
                placeholder="Ex: Terminei 'Psicologia Financeira'"
                className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Tipo de Meta</label>
              <select
                value={newGoal.direction}
                onChange={(e) =>
                  setNewGoal({
                    ...newGoal,
                    direction: e.target.value as "higher_is_better" | "lower_is_better" | "stay_under",
                  })
                }
                className="w-full rounded-lg bg-surface-950 border border-slate-700 px-3 py-2 text-sm text-white"
              >
                <option value="higher_is_better">Alcançar no mínimo (≥ alvo)</option>
                <option value="stay_under">Não ultrapassar / Teto (≤ limite)</option>
                <option value="lower_is_better">Reduzir até (ex.: peso corporal)</option>
              </select>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setCheckinGoal(null)}
                className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300"
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-emerald-600 hover:bg-emerald-500 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
              >
                {saving ? "Salvando..." : "Salvar Check-in"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
