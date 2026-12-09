"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  BarChart3,
  HeartPulse,
  Landmark,
  LogOut,
  RefreshCw,
  Sparkles,
  Target,
} from "lucide-react";
import type { User } from "firebase/auth";
import { api, BalanceSheetResponse, DashboardOverview, PLResponse } from "@/lib/api";
import { IS_AUTH_ENABLED, signOutUser, subscribeAuth } from "@/lib/firebase";
import OverviewTab from "@/components/OverviewTab";
import PLTab from "@/components/PLTab";
import BalanceSheetTab from "@/components/BalanceSheetTab";
import InsightsTab from "@/components/InsightsTab";
import LoginScreen from "@/components/LoginScreen";

type TabId = "overview" | "pl" | "balance" | "lifestyle" | "insights";

export default function HomePage() {
  const [authReady, setAuthReady] = useState(!IS_AUTH_ENABLED);
  const [user, setUser] = useState<User | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [selectedYear, setSelectedYear] = useState<number>(() => new Date().getFullYear());
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [pl, setPl] = useState<PLResponse | null>(null);
  const [bs, setBs] = useState<BalanceSheetResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!IS_AUTH_ENABLED) return;
    const unsub = subscribeAuth((u) => {
      setUser(u);
      setAuthReady(true);
    });
    return () => unsub();
  }, []);

  const fetchAll = useCallback(async (year = selectedYear) => {
    if (IS_AUTH_ENABLED && !user) return;
    setLoading(true);
    setError(null);
    try {
      const [ov, plData, bsData] = await Promise.all([
        api.getOverview(year),
        api.getPL(year),
        api.getBalanceSheet(),
      ]);
      setOverview(ov);
      setPl(plData);
      setBs(bsData);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível conectar na API FastAPI."
      );
    } finally {
      setLoading(false);
    }
  }, [selectedYear, user]);

  useEffect(() => {
    if (!authReady) return;
    if (IS_AUTH_ENABLED && !user) return;
    fetchAll(selectedYear);
  }, [authReady, user, fetchAll, selectedYear]);

  if (IS_AUTH_ENABLED && !authReady) {
    return (
      <div className="min-h-screen bg-surface-950 flex items-center justify-center text-sm text-slate-400">
        Verificando sessão...
      </div>
    );
  }

  if (IS_AUTH_ENABLED && !user) {
    return <LoginScreen />;
  }

  const availableYears = overview?.available_years || [selectedYear];

  const tabs: Array<{ id: TabId; label: string; icon: React.ReactNode }> = [
    { id: "overview", label: `Metas ${selectedYear}`, icon: <Target className="w-4 h-4" /> },
    { id: "pl", label: "P&L Mensal", icon: <BarChart3 className="w-4 h-4" /> },
    { id: "balance", label: "Balanço Patrimonial", icon: <Landmark className="w-4 h-4" /> },
    { id: "lifestyle", label: "Saúde & Estudos", icon: <HeartPulse className="w-4 h-4" /> },
    { id: "insights", label: "Insights IA", icon: <Sparkles className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen flex flex-col">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/90 bg-surface-950/90 backdrop-blur">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-emerald-500 to-indigo-600 flex items-center justify-center font-bold text-white text-sm">
              MJ
            </div>
            <div>
              <h1 className="text-sm sm:text-base font-bold text-white leading-tight">
                Metas Jospin
              </h1>
              <p className="text-[11px] text-slate-400">
                GCP: <span className="text-emerald-400">{overview?.gcp_project_id || "metas-jospin"}</span>
                {overview && (
                  <span className="ml-2 px-1.5 py-0.5 rounded bg-slate-800 text-[10px] uppercase text-slate-300">
                    {overview.backend_mode}
                  </span>
                )}
              </p>
            </div>
          </div>

          <nav className="hidden md:flex items-center gap-1 bg-surface-900 p-1 rounded-xl border border-slate-800">
            {tabs.map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-2 px-3.5 py-1.5 rounded-lg text-xs font-medium transition ${
                  activeTab === tab.id
                    ? "bg-indigo-600 text-white shadow"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                {tab.icon}
                {tab.label}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2">
            <select
              aria-label="Ano de referência"
              value={selectedYear}
              onChange={(e) => setSelectedYear(Number(e.target.value))}
              className="rounded-lg bg-surface-900 border border-slate-700 px-2.5 py-1.5 text-xs font-semibold text-white"
            >
              {availableYears.map((y) => (
                <option key={y} value={y}>
                  {y} {y === overview?.current_year ? "(Atual)" : ""}
                </option>
              ))}
            </select>
            <button
              onClick={() => fetchAll(selectedYear)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-surface-900 border border-slate-800 hover:border-slate-700 px-3 py-1.5 text-xs text-slate-300"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
              Atualizar
            </button>
            {IS_AUTH_ENABLED && user && (
              <button
                onClick={() => signOutUser()}
                title={`Sair (${user.email})`}
                className="inline-flex items-center gap-1.5 rounded-lg bg-surface-900 border border-slate-800 hover:border-rose-500/50 px-2.5 py-1.5 text-xs text-slate-400 hover:text-rose-300"
              >
                <LogOut className="w-3.5 h-3.5" />
                Sair
              </button>
            )}
          </div>
        </div>

        {/* Mobile Nav */}
        <div className="md:hidden flex items-center gap-1 px-4 pb-2 overflow-x-auto">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap ${
                activeTab === tab.id
                  ? "bg-indigo-600 text-white"
                  : "bg-surface-900 text-slate-400"
              }`}
            >
              {tab.icon}
              {tab.label}
            </button>
          ))}
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        {error ? (
          <div className="rounded-xl bg-rose-950/40 border border-rose-500/40 p-6 text-sm text-rose-200">
            <div className="font-semibold">Erro ao carregar dados da API</div>
            <p className="mt-1 text-xs text-rose-300/90">{error}</p>
            <p className="mt-3 text-xs text-slate-300">
              Certifique-se de que o backend FastAPI está rodando em{" "}
              <code className="bg-slate-900 px-1.5 py-0.5 rounded">http://localhost:8000</code>.
            </p>
          </div>
        ) : loading && !overview ? (
          <div className="py-20 text-center text-sm text-slate-400">
            Carregando Metas Jospin...
          </div>
        ) : (
          <>
            {activeTab === "overview" && overview && (
              <OverviewTab overview={overview} onRefresh={() => fetchAll(selectedYear)} />
            )}
            {activeTab === "pl" && pl && (
              <PLTab
                pl={pl}
                year={selectedYear}
                onYearChange={(y) => setSelectedYear(y)}
                onRefresh={() => fetchAll(selectedYear)}
              />
            )}
            {activeTab === "balance" && bs && (
              <BalanceSheetTab bs={bs} onRefresh={() => fetchAll(selectedYear)} />
            )}
            {activeTab === "lifestyle" && overview && (
              <OverviewTab
                overview={overview}
                onRefresh={() => fetchAll(selectedYear)}
                initialCategoryFilter="SAUDE"
              />
            )}
            {activeTab === "insights" && <InsightsTab year={selectedYear} />}
          </>
        )}
      </main>
    </div>
  );
}
