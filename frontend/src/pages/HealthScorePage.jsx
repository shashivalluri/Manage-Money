import React, { useEffect, useState } from 'react';
import { HeartPulse, CheckCircle2, AlertCircle, Lightbulb, Info } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { ErrorState, Skeleton } from '../components/ui/Common';

export function HealthScorePage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/analytics/health-score')
      .then(({ data: res }) => setData(res))
      .catch((err) => setError(extractErrorMessage(err)))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <Skeleton className="h-96" />;
  if (error) return <ErrorState message={error} />;

  const scoreColor =
    data.overall_score >= 80
      ? 'text-emerald-600 dark:text-emerald-400'
      : data.overall_score >= 65
      ? 'text-sky-600 dark:text-sky-400'
      : data.overall_score >= 45
      ? 'text-amber-600 dark:text-amber-400'
      : 'text-rose-600 dark:text-rose-400';

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900 dark:text-white">Financial Health Score</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Transparent personal wellness metric computed strictly from your recorded 90-day activity
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Overall Score Card */}
        <div className="card p-6 flex flex-col items-center justify-center text-center">
          <div className="h-12 w-12 rounded-2xl bg-emerald-50 dark:bg-emerald-500/15 flex items-center justify-center mb-3">
            <HeartPulse className="h-6 w-6 text-emerald-600 dark:text-emerald-400" />
          </div>
          <div className="text-xs uppercase tracking-wider font-semibold text-slate-400">Overall Score</div>
          <div className={`text-5xl font-bold tracking-tight mt-1 tabular-nums ${scoreColor}`}>
            {data.overall_score}
            <span className="text-xl text-slate-400 font-normal">/100</span>
          </div>
          <span className="mt-2 px-3 py-1 rounded-full text-xs font-semibold bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200">
            {data.grade}
          </span>
          <p className="text-[11px] text-slate-500 mt-4 leading-relaxed">{data.methodology}</p>
        </div>

        {/* Components Breakdown */}
        <div className="card p-6 lg:col-span-2 space-y-4">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Score Components</h2>
          <div className="space-y-4">
            {data.components.map((c) => {
              const pct = Math.min(100, (c.score / c.max_score) * 100);
              return (
                <div key={c.name}>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="font-medium text-slate-800 dark:text-slate-100">
                      {c.name} <span className="text-slate-400 font-normal">({c.value})</span>
                    </span>
                    <span className="font-semibold tabular-nums text-slate-700 dark:text-slate-200">
                      {c.score} / {c.max_score}
                    </span>
                  </div>
                  <div className="h-2.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                    <div className="h-full rounded-full bg-emerald-500 transition-all" style={{ width: `${pct}%` }} />
                  </div>
                  <p className="text-[11px] text-slate-500 mt-1">{c.explanation}</p>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Strengths / Improvements / Suggestions */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="card p-5 space-y-2.5">
          <h3 className="text-sm font-semibold text-emerald-700 dark:text-emerald-400 flex items-center gap-1.5">
            <CheckCircle2 className="h-4 w-4" /> Strengths
          </h3>
          {data.strengths.length === 0 ? (
            <p className="text-xs text-slate-500">Add more transactions and budgets to reveal strengths.</p>
          ) : (
            <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
              {data.strengths.map((s) => <li key={s}>• {s}</li>)}
            </ul>
          )}
        </div>
        <div className="card p-5 space-y-2.5">
          <h3 className="text-sm font-semibold text-amber-700 dark:text-amber-400 flex items-center gap-1.5">
            <AlertCircle className="h-4 w-4" /> Areas to Improve
          </h3>
          {data.improvements.length === 0 ? (
            <p className="text-xs text-slate-500">No major weak spots detected right now.</p>
          ) : (
            <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
              {data.improvements.map((s) => <li key={s}>• {s}</li>)}
            </ul>
          )}
        </div>
        <div className="card p-5 space-y-2.5">
          <h3 className="text-sm font-semibold text-sky-700 dark:text-sky-400 flex items-center gap-1.5">
            <Lightbulb className="h-4 w-4" /> Actionable Suggestions
          </h3>
          {data.suggestions.length === 0 ? (
            <p className="text-xs text-slate-500">Keep recording transactions consistently.</p>
          ) : (
            <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
              {data.suggestions.map((s) => <li key={s}>• {s}</li>)}
            </ul>
          )}
        </div>
      </div>

      <div className="rounded-lg bg-slate-100 dark:bg-slate-800/70 p-3 flex gap-2 text-xs text-slate-600 dark:text-slate-300">
        <Info className="h-4 w-4 shrink-0 mt-0.5 text-slate-500" />
        <span>{data.disclaimer}</span>
      </div>
    </div>
  );
}
