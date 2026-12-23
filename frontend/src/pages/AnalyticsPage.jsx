import React, { useEffect, useState } from 'react';
import { BarChart3, AlertTriangle, TrendingUp, TrendingDown, Repeat, Info } from 'lucide-react';
import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { formatCurrency, formatShortDate } from '../utils/format';
import { EmptyState, ErrorState, Skeleton } from '../components/ui/Common';

export function AnalyticsPage() {
  const { user } = useAuth();
  const currency = user?.currency || 'USD';
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/analytics/ml')
      .then(({ data: res }) => setData(res))
      .catch((err) => setError(extractErrorMessage(err)))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-12 w-72" />
        <Skeleton className="h-80" />
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
        </div>
      </div>
    );
  }
  if (error) return <ErrorState message={error} />;

  const ep = data.expense_prediction;
  const sp = data.spending_patterns;
  const ad = data.anomaly_detection;
  const sav = data.savings_prediction;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900 dark:text-white">ML Predictive Analytics</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Expense forecasting, spending habit shifts, IsolationForest anomaly detection, and savings projections
        </p>
      </div>

      {/* Expense Prediction */}
      <div className="card p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Expense Prediction (Actual vs Estimated)</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">{ep.message}</p>
          </div>
          {ep.has_sufficient_data && (
            <div className="text-right">
              <div className="text-[11px] text-slate-500">Next Month Estimate</div>
              <div className="text-lg font-semibold text-emerald-600 dark:text-emerald-400 tabular-nums">
                {formatCurrency(ep.next_month_estimate, currency)}
              </div>
              <div className="text-[10px] text-slate-400">
                Range: {formatCurrency(ep.confidence_band?.low, currency)} – {formatCurrency(ep.confidence_band?.high, currency)}
              </div>
            </div>
          )}
        </div>

        {!ep.has_sufficient_data ? (
          <EmptyState
            icon={BarChart3}
            title="More history needed for forecasting"
            description={`You currently have ${ep.historical_months} month(s) of recorded expenses. Record across at least 3 distinct months to enable Ridge regression forecasting.`}
          />
        ) : (
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={ep.series}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.2)" vertical={false} />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#94a3b8' }} />
                <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} />
                <Tooltip formatter={(val) => (val != null ? formatCurrency(val, currency) : '—')} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="actual" name="Actual Spend" fill="#0f766e" radius={[4, 4, 0, 0]} />
                <Line type="monotone" dataKey="predicted" name="Estimated / Trend" stroke="#f59e0b" strokeWidth={2.5} dot={{ r: 4 }} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Spending Patterns & Anomaly Detection */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="card p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Spending Pattern Shifts (30d vs Prior 30d)</h2>
          {sp.changing_habits.length === 0 ? (
            <p className="text-xs text-slate-500">No significant (&ge;15%) category shifts detected between the last two 30-day windows.</p>
          ) : (
            <div className="space-y-2.5">
              {sp.changing_habits.map((h) => (
                <div key={h.category} className="flex items-center justify-between text-xs p-2.5 rounded-lg bg-slate-50 dark:bg-[#12171e]">
                  <div className="flex items-center gap-2">
                    {h.direction === 'up' ? (
                      <TrendingUp className="h-4 w-4 text-rose-500" />
                    ) : (
                      <TrendingDown className="h-4 w-4 text-emerald-500" />
                    )}
                    <div>
                      <div className="font-medium text-slate-900 dark:text-white">{h.category}</div>
                      <div className="text-[11px] text-slate-500">
                        {formatCurrency(h.prior_30_days, currency)} → {formatCurrency(h.last_30_days, currency)}
                      </div>
                    </div>
                  </div>
                  <span className={`font-semibold tabular-nums ${h.direction === 'up' ? 'text-rose-600' : 'text-emerald-600'}`}>
                    {h.change_percent > 0 ? '+' : ''}{h.change_percent}%
                  </span>
                </div>
              ))}
            </div>
          )}

          <div className="pt-3 border-t border-slate-100 dark:border-[#242e3b]">
            <h3 className="text-xs font-semibold text-slate-700 dark:text-slate-200 mb-2 flex items-center gap-1.5">
              <Repeat className="h-3.5 w-3.5 text-emerald-600" /> Detected Recurring Merchants
            </h3>
            {sp.recurring_patterns.length === 0 ? (
              <p className="text-xs text-slate-500">No recurring patterns detected yet.</p>
            ) : (
              <div className="space-y-1.5">
                {sp.recurring_patterns.map((r) => (
                  <div key={r.merchant} className="flex justify-between text-xs">
                    <span className="text-slate-700 dark:text-slate-300">{r.merchant} ({r.occurrences}×)</span>
                    <span className="font-medium tabular-nums">{formatCurrency(r.average_amount, currency)} avg</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="card p-5 space-y-4">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Anomaly Detection</h2>
            <p className="text-xs text-slate-500">
              Method: {ad.method} · Analyzed {ad.total_transactions_analyzed} transaction(s)
            </p>
          </div>
          {ad.anomalies.length === 0 ? (
            <EmptyState
              icon={AlertTriangle}
              title="No unusual transactions flagged"
              description={ad.total_transactions_analyzed < ad.minimum_recommended
                ? `Record at least ${ad.minimum_recommended} expenses for IsolationForest outlier analysis.`
                : 'All analyzed expenses fall within expected spending ranges.'}
            />
          ) : (
            <div className="space-y-2.5 max-h-80 overflow-y-auto">
              {ad.anomalies.map((a) => (
                <div key={a.id} className="rounded-lg border border-amber-200 dark:border-amber-500/30 bg-amber-50/60 dark:bg-amber-500/10 p-3 text-xs space-y-1">
                  <div className="flex justify-between font-semibold text-slate-900 dark:text-white">
                    <span>{a.merchant} ({a.category})</span>
                    <span className="text-amber-700 dark:text-amber-300 tabular-nums">{formatCurrency(a.amount, currency)}</span>
                  </div>
                  <p className="text-[11px] text-slate-600 dark:text-slate-300">{a.reason}</p>
                  <div className="text-[10px] text-slate-400">{formatShortDate(a.date)}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Savings Prediction */}
      <div className="card p-5 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Savings Prediction & Goal ETAs</h2>
          {sav.average_monthly_net_savings != null && (
            <span className="text-xs font-medium text-emerald-600 dark:text-emerald-400">
              Avg monthly net savings: {formatCurrency(sav.average_monthly_net_savings, currency)}
            </span>
          )}
        </div>
        <div className="flex items-start gap-2 text-xs text-slate-500 bg-slate-50 dark:bg-[#12171e] rounded-lg p-2.5">
          <Info className="h-3.5 w-3.5 shrink-0 mt-0.5" />
          <span>{sav.uncertainty_note}</span>
        </div>
        {sav.goal_projections.length > 0 && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 pt-1">
            {sav.goal_projections.map((gp) => (
              <div key={gp.goal_id} className="rounded-lg border border-slate-200 dark:border-[#242e3b] p-3 text-xs space-y-1">
                <div className="font-semibold text-slate-900 dark:text-white">{gp.name}</div>
                <div className="text-slate-500">Remaining: {formatCurrency(gp.remaining, currency)}</div>
                <div className="text-emerald-600 dark:text-emerald-400 font-medium">
                  Est. completion: {gp.estimated_completion_date ? formatShortDate(gp.estimated_completion_date) : 'Set contribution'}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
