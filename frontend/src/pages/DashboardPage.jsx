import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Wallet,
  TrendingUp,
  TrendingDown,
  PiggyBank,
  ArrowUpRight,
  ArrowDownRight,
  Calendar,
  AlertTriangle,
  Plus,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  Legend,
} from 'recharts';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { formatCurrency, formatShortDate } from '../utils/format';
import { EmptyState, ErrorState, Skeleton, StatCard } from '../components/ui/Common';

export function DashboardPage() {
  const { user } = useAuth();
  const currency = user?.currency || 'USD';
  const [period, setPeriod] = useState('month');
  const [customFrom, setCustomFrom] = useState('');
  const [customTo, setCustomTo] = useState('');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = { period };
      if (period === 'custom' && customFrom && customTo) {
        params.date_from = customFrom;
        params.date_to = customTo;
      }
      const { data: res } = await api.get('/dashboard/summary', { params });
      setData(res);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [period, customFrom, customTo]);

  useEffect(() => {
    if (period === 'custom' && (!customFrom || !customTo)) return;
    loadDashboard();
  }, [loadDashboard, period, customFrom, customTo]);

  return (
    <div className="space-y-6">
      {/* Header & Filters */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-white tracking-tight">
            Financial Dashboard
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            {data ? `Showing ${formatShortDate(data.date_from)} – ${formatShortDate(data.date_to)}` : 'Real-time overview computed from your database records'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 dark:border-[#2a3442] bg-white dark:bg-[#171d25] p-1">
            {[
              { id: 'month', label: 'This Month' },
              { id: 'year', label: 'This Year' },
              { id: 'all', label: 'All Time' },
              { id: 'custom', label: 'Custom' },
            ].map((opt) => (
              <button
                key={opt.id}
                onClick={() => setPeriod(opt.id)}
                className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                  period === opt.id
                    ? 'bg-emerald-600 text-white shadow-sm'
                    : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
          {period === 'custom' && (
            <div className="flex items-center gap-1.5">
              <input type="date" className="input py-1.5 text-xs w-auto" value={customFrom} onChange={(e) => setCustomFrom(e.target.value)} />
              <span className="text-xs text-slate-400">to</span>
              <input type="date" className="input py-1.5 text-xs w-auto" value={customTo} onChange={(e) => setCustomTo(e.target.value)} />
            </div>
          )}
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={loadDashboard} />}

      {loading && !data && (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-32" />)}
        </div>
      )}

      {data && (
        <>
          {/* KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            <StatCard
              label="Available Balance"
              value={formatCurrency(data.available_balance, currency)}
              sub={`${formatCurrency(data.allocated_in_goals, currency)} allocated in goals`}
              icon={Wallet}
              accent="emerald"
            />
            <StatCard
              label="Total Income"
              value={formatCurrency(data.total_income, currency)}
              sub="Selected period earnings"
              icon={TrendingUp}
              accent="sky"
            />
            <StatCard
              label="Total Expenses"
              value={formatCurrency(data.total_expenses, currency)}
              sub={data.budget_limit > 0 ? `${data.budget_utilization_percent.toFixed(1)}% of active budget` : 'No budget set yet'}
              icon={TrendingDown}
              accent="rose"
            />
            <StatCard
              label="Net Savings"
              value={formatCurrency(data.net_savings, currency)}
              trend={{
                text: `${data.monthly_savings_percent.toFixed(1)}% rate`,
                positive: data.net_savings >= 0,
              }}
              sub="Income minus expenses"
              icon={PiggyBank}
              accent="violet"
            />
          </div>

          {/* Charts Row */}
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
            <div className="card p-5 xl:col-span-2">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                    Income vs Expenses
                  </h2>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    Monthly cashflow comparison from recorded transactions
                  </p>
                </div>
              </div>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.monthly_trend} barGap={6}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.2)" vertical={false} />
                    <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                    <Tooltip
                      formatter={(val) => formatCurrency(val, currency)}
                      contentStyle={{
                        backgroundColor: '#171d25',
                        border: '1px solid #2a3442',
                        borderRadius: 8,
                        color: '#f8fafc',
                        fontSize: 12,
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="income" name="Income" fill="#10b981" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="expenses" name="Expenses" fill="#f43f5e" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card p-5 flex flex-col">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Spending Distribution</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400 mb-2">Breakdown by expense category</p>
              {data.spending_distribution.length === 0 ? (
                <div className="flex-1 flex items-center justify-center">
                  <EmptyState
                    icon={TrendingDown}
                    title="No expenses yet"
                    description="Add expenses in this period to see your category breakdown."
                  />
                </div>
              ) : (
                <div className="flex-1 flex flex-col justify-between">
                  <div className="h-48">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={data.spending_distribution}
                          dataKey="amount"
                          nameKey="name"
                          cx="50%"
                          cy="50%"
                          innerRadius={48}
                          outerRadius={76}
                          paddingAngle={2}
                        >
                          {data.spending_distribution.map((entry) => (
                            <Cell key={entry.category_id} fill={entry.color || '#10b981'} />
                          ))}
                        </Pie>
                        <Tooltip formatter={(val) => formatCurrency(val, currency)} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="space-y-1.5 mt-2">
                    {data.spending_distribution.slice(0, 5).map((cat) => (
                      <div key={cat.category_id} className="flex items-center justify-between text-xs">
                        <div className="flex items-center gap-2 truncate">
                          <span className="h-2.5 w-2.5 rounded-full shrink-0" style={{ backgroundColor: cat.color }} />
                          <span className="text-slate-700 dark:text-slate-300 truncate">{cat.name}</span>
                        </div>
                        <span className="font-medium text-slate-900 dark:text-white tabular-nums">
                          {formatCurrency(cat.amount, currency)} ({cat.percentage.toFixed(0)}%)
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Bottom Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {/* Recent Transactions */}
            <div className="card p-5 lg:col-span-2">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Recent Transactions</h2>
                <div className="flex gap-2">
                  <Link to="/income" className="text-xs font-medium text-emerald-600 hover:underline">Income</Link>
                  <span className="text-slate-300 dark:text-slate-700">|</span>
                  <Link to="/expenses" className="text-xs font-medium text-emerald-600 hover:underline">Expenses</Link>
                </div>
              </div>
              {data.recent_transactions.length === 0 ? (
                <EmptyState
                  icon={Plus}
                  title="No transactions recorded"
                  description="Start by adding your income sources or daily expenses."
                  action={
                    <div className="flex gap-2">
                      <Link to="/income" className="btn-secondary text-xs">Add Income</Link>
                      <Link to="/expenses" className="btn-primary text-xs">Add Expense</Link>
                    </div>
                  }
                />
              ) : (
                <div className="divide-y divide-slate-100 dark:divide-[#242e3b]">
                  {data.recent_transactions.map((tx) => (
                    <div key={tx.id} className="py-2.5 flex items-center justify-between gap-3">
                      <div className="flex items-center gap-3 min-w-0">
                        <div
                          className={`h-8 w-8 rounded-lg flex items-center justify-center shrink-0 ${
                            tx.type === 'income'
                              ? 'bg-emerald-50 text-emerald-600 dark:bg-emerald-500/10 dark:text-emerald-400'
                              : 'bg-rose-50 text-rose-600 dark:bg-rose-500/10 dark:text-rose-400'
                          }`}
                        >
                          {tx.type === 'income' ? <ArrowUpRight className="h-4 w-4" /> : <ArrowDownRight className="h-4 w-4" />}
                        </div>
                        <div className="min-w-0">
                          <div className="text-sm font-medium text-slate-900 dark:text-white truncate flex items-center gap-1.5">
                            {tx.title}
                            {tx.is_anomaly && (
                              <span title="Flagged as unusual spending" className="text-amber-500">
                                <AlertTriangle className="h-3.5 w-3.5" />
                              </span>
                            )}
                          </div>
                          <div className="text-[11px] text-slate-500 dark:text-slate-400">
                            {tx.category} · {formatShortDate(tx.date)}
                          </div>
                        </div>
                      </div>
                      <span
                        className={`text-sm font-semibold tabular-nums shrink-0 ${
                          tx.type === 'income'
                            ? 'text-emerald-600 dark:text-emerald-400'
                            : 'text-slate-900 dark:text-slate-100'
                        }`}
                      >
                        {tx.type === 'income' ? '+' : '-'}{formatCurrency(tx.amount, currency)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Budgets & Upcoming */}
            <div className="space-y-4">
              <div className="card p-5">
                <div className="flex items-center justify-between mb-3">
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Budget Utilization</h2>
                  <Link to="/budgets" className="text-xs text-emerald-600 hover:underline">Manage</Link>
                </div>
                {data.budgets.length === 0 ? (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    No monthly budgets configured yet.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {data.budgets.slice(0, 4).map((b) => {
                      const pct = Math.min(100, Number(b.utilization_percent));
                      const barColor =
                        b.status === 'exceeded'
                          ? 'bg-rose-500'
                          : b.status === 'approaching'
                          ? 'bg-amber-500'
                          : 'bg-emerald-500';
                      return (
                        <div key={b.id}>
                          <div className="flex justify-between text-xs mb-1">
                            <span className="font-medium text-slate-700 dark:text-slate-200 truncate">{b.name}</span>
                            <span className="text-slate-500 tabular-nums">{Number(b.utilization_percent).toFixed(0)}%</span>
                          </div>
                          <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                            <div className={`h-full rounded-full ${barColor}`} style={{ width: `${pct}%` }} />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="card p-5">
                <div className="flex items-center justify-between mb-3">
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Upcoming Payments</h2>
                  <Link to="/subscriptions" className="text-xs text-emerald-600 hover:underline">View all</Link>
                </div>
                {data.upcoming_payments.length === 0 ? (
                  <p className="text-xs text-slate-500 dark:text-slate-400">No upcoming renewals in the next 30 days.</p>
                ) : (
                  <div className="space-y-2.5">
                    {data.upcoming_payments.map((p) => (
                      <div key={p.id} className="flex items-center justify-between text-xs">
                        <div className="flex items-center gap-2 min-w-0">
                          <Calendar className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                          <div className="truncate">
                            <div className="font-medium text-slate-800 dark:text-slate-200 truncate">{p.name}</div>
                            <div className="text-[11px] text-slate-500">Due in {p.days_until}d</div>
                          </div>
                        </div>
                        <span className="font-semibold text-slate-900 dark:text-white tabular-nums">
                          {formatCurrency(p.amount, currency)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
