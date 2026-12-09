"use client";

import React, { useState } from "react";
import { Lock, ShieldCheck } from "lucide-react";
import { signInWithGoogle } from "@/lib/firebase";

interface Props {
  errorMessage?: string | null;
}

export default function LoginScreen({ errorMessage }: Props) {
  const [loading, setLoading] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  async function handleLogin() {
    setLoading(true);
    setLocalError(null);
    try {
      await signInWithGoogle();
    } catch (err) {
      setLocalError(
        err instanceof Error ? err.message : "Não foi possível concluir o login com Google."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-surface-950 flex items-center justify-center p-4">
      <div className="w-full max-w-md rounded-2xl bg-surface-900 border border-slate-800 p-8 shadow-2xl space-y-6 text-center">
        <div className="mx-auto w-14 h-14 rounded-2xl bg-gradient-to-br from-emerald-500 to-indigo-600 flex items-center justify-center font-bold text-white text-xl shadow-lg">
          MJ
        </div>

        <div>
          <h1 className="text-xl font-bold text-white">Metas Jospin</h1>
          <p className="mt-1 text-xs text-slate-400">
            Cockpit Pessoal, Financeiro &amp; Patrimonial
          </p>
        </div>

        <div className="rounded-xl bg-surface-950/80 border border-slate-800 p-4 text-xs text-slate-300 flex items-center gap-3 text-left">
          <ShieldCheck className="w-5 h-5 text-emerald-400 shrink-0" />
          <span>
            Acesso protegido por <strong>Firebase Auth</strong> e restrito exclusivamente à
            conta Google do proprietário.
          </span>
        </div>

        {(errorMessage || localError) && (
          <div className="rounded-lg bg-rose-950/50 border border-rose-500/40 p-3 text-xs text-rose-200">
            {errorMessage || localError}
          </div>
        )}

        <button
          onClick={handleLogin}
          disabled={loading}
          className="w-full inline-flex items-center justify-center gap-2.5 rounded-xl bg-white hover:bg-slate-100 text-slate-900 font-semibold py-3 px-4 text-sm transition disabled:opacity-50"
        >
          <Lock className="w-4 h-4 text-indigo-600" />
          {loading ? "Conectando..." : "Entrar com Google"}
        </button>
      </div>
    </div>
  );
}
