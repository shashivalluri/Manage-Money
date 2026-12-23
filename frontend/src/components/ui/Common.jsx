import React from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';

export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-12 px-4">
      {Icon && (
        <div className="h-12 w-12 rounded-xl bg-emerald-50 dark:bg-emerald-500/10 flex items-center justify-center mb-3">
          <Icon className="h-6 w-6 text-emerald-600 dark:text-emerald-400" />
        </div>
      )}
      <h4 className="text-sm font-semibold text-slate-900 dark:text-white">{title}</h4>
      {description && (
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-sm leading-relaxed">
          {description}
        </p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="card p-6 flex flex-col items-center justify-center text-center">
      <div className="h-10 w-10 rounded-full bg-rose-50 dark:bg-rose-500/10 flex items-center justify-center mb-3">
        <AlertCircle className="h-5 w-5 text-rose-600 dark:text-rose-400" />
      </div>
      <h4 className="text-sm font-semibold text-slate-900 dark:text-white">Unable to load data</h4>
      <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-md">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="btn-secondary mt-4">
          <RefreshCw className="h-3.5 w-3.5" /> Retry
        </button>
      )}
    </div>
  );
}

export function Skeleton({ className = '' }) {
  return <div className={`animate-pulse rounded-lg bg-slate-200/70 dark:bg-slate-800/70 ${className}`} />;
}

export function StatCard({ label, value, sub, icon: Icon, trend, accent = 'emerald' }) {
  const accentMap = {
    emerald: 'bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-400',
    rose: 'bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-400',
    sky: 'bg-sky-50 text-sky-600 dark:bg-sky-500/10 dark:text-sky-400',
    amber: 'bg-amber-50 text-amber-600 dark:bg-amber-500/10 dark:text-amber-400',
    violet: 'bg-violet-50 text-violet-600 dark:bg-violet-500/10 dark:text-violet-400',
    slate: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
  };
  return (
    <div className="card p-5 flex flex-col justify-between gap-3">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-slate-500 dark:text-slate-400">{label}</span>
        {Icon && (
          <div className={`h-8 w-8 rounded-lg flex items-center justify-center shrink-0 ${accentMap[accent] || accentMap.emerald}`}>
            <Icon className="h-4 w-4" />
          </div>
        )}
      </div>
      <div>
        <div className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-white tabular-nums">
          {value}
        </div>
        {(sub || trend) && (
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 flex items-center gap-1.5">
            {trend && <span className={trend.positive ? 'text-emerald-600 dark:text-emerald-400 font-medium' : 'text-rose-600 dark:text-rose-400 font-medium'}>{trend.text}</span>}
            {sub}
          </p>
        )}
      </div>
    </div>
  );
}
