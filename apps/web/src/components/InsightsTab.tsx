"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Lightbulb, RefreshCw, Sparkles } from "lucide-react";
import { api, InsightsResponse } from "@/lib/api";

interface Props {
  year: number;
}

export default function InsightsTab({ year }: Props) {
  const [data, setData] = useState<InsightsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getInsights(year);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao gerar insights.");
    } finally {
      setLoading(false);
    }
  }, [year]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading && !data) {
    return (
      <div className="rounded-xl bg-surface-900 border border-slate-800 p-10 text-center text-sm text-slate-400">
        Analisando P&amp;L, Balanço Patrimonial e Metas de {year}...
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-xl bg-rose-950/40 border border-rose-500/40 p-6 text-sm text-rose-200">
        {error}
      </div>
    );
  }

  if (!data) return null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-indigo-400" />
            Insights Executivos &amp; Projeções ({year})
          </h2>
          <p className="text-xs text-slate-400">
            Motor:{" "}
            <span className="text-emerald-400 font-medium">
              {data.source === "gemini" ? `Gemini (${data.model})` : "Motor Analítico Local (adicione gemini-api-key no Secret Manager para ativar Gemini)"}
            </span>
          </p>
        </div>

        <button
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-xs font-medium text-white transition disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          {loading ? "Analisando..." : "Atualizar Análise"}
        </button>
      </div>

      {/* Resumo Executivo */}
      <div className="rounded-2xl bg-gradient-to-br from-indigo-950/60 via-surface-900 to-emerald-950/40 border border-indigo-500/30 p-6">
        <div className="text-xs uppercase tracking-wider text-indigo-300 font-semibold">
          Resumo Executivo
        </div>
        <p className="mt-2 text-sm sm:text-base text-slate-100 leading-relaxed">
          {data.executive_summary}
        </p>
      </div>

      {/* 3 Colunas: Destaques, Alertas e Recomendações */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-emerald-400">
            <CheckCircle2 className="w-4 h-4" />
            Destaques Positivos
          </div>
          <ul className="space-y-2.5 text-xs text-slate-300 leading-relaxed">
            {data.highlights.map((item, idx) => (
              <li key={idx} className="rounded-lg bg-emerald-500/5 border border-emerald-500/15 p-3">
                {item}
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-amber-400">
            <AlertTriangle className="w-4 h-4" />
            Pontos de Atenção
          </div>
          <ul className="space-y-2.5 text-xs text-slate-300 leading-relaxed">
            {data.alerts.map((item, idx) => (
              <li key={idx} className="rounded-lg bg-amber-500/5 border border-amber-500/15 p-3">
                {item}
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-xl bg-surface-900 border border-slate-800 p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-sky-400">
            <Lightbulb className="w-4 h-4" />
            Recomendações (Próximos 30 dias)
          </div>
          <ul className="space-y-2.5 text-xs text-slate-300 leading-relaxed">
            {data.recommendations.map((item, idx) => (
              <li key={idx} className="rounded-lg bg-sky-500/5 border border-sky-500/15 p-3">
                {item}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
