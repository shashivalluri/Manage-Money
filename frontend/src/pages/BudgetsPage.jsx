import React, { useCallback, useEffect, useState } from 'react';
import { Plus, Wallet, Trash2, Pencil, AlertCircle, CheckCircle2, Lightbulb } from 'lucide-react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from 'recharts';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/AppContext';
import { currentMonthISO, formatCurrency } from '../utils/format';
import { Modal } from '../components/ui/Modal';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { EmptyState } from '../components/ui/Common';

export function BudgetsPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const currency = user?.currency || 'USD';

  const [month, setMonth] = useState(currentMonthISO());
  const [budgets, setBudgets] = useState([]);
  const [categories, setCategories] = useState([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({ name: '', category_id: '', amount: '', month: currentMonthISO() });
  const [deleteTarget, setDeleteTarget] = useState(null);

  const loadData = useCallback(async () => {
    const [bRes, cRes] = await Promise.all([
      api.get('/budgets', { params: { month } }),
      api.get('/categories', { params: { type: 'expense' } }),
    ]);
    setBudgets(bRes.data);
    setCategories(cRes.data);
  }, [month]);

  useEffect(() => { loadData(); }, [loadData]);

  const openCreate = () => {
    setEditing(null);
    setForm({ name: '', category_id: '', amount: '', month });
    setModalOpen(true);
  };

  const openEdit = (b) => {
    setEditing(b);
    setForm({ name: b.name, category_id: b.category_id ?? '', amount: b.amount, month: b.month });
    setModalOpen(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        name: form.name,
        category_id: form.category_id === '' ? null : Number(form.category_id),
        amount: Number(form.amount),
        period: 'monthly',
        month: form.month,
      };
      if (editing) {
        await api.put(`/budgets/${editing.id}`, payload);
        toast('Budget updated.');
      } else {
        await api.post('/budgets', payload);
        toast('Budget created.');
      }
      setModalOpen(false);
      loadData();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleDelete = async () => {
    try {
      await api.delete(`/budgets/${deleteTarget.id}`);
      toast('Budget deleted.');
      setDeleteTarget(null);
      loadData();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const chartData = budgets.map((b) => ({
    name: b.name.length > 14 ? `${b.name.slice(0, 14)}…` : b.name,
    Planned: Number(b.amount),
    Actual: Number(b.spent),
  }));

  const statusMeta = {
    safe: { label: 'Safe', cls: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300', bar: 'bg-emerald-500', icon: CheckCircle2 },
    approaching: { label: 'Approaching Limit', cls: 'bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300', bar: 'bg-amber-500', icon: AlertCircle },
    exceeded: { label: 'Exceeded', cls: 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300', bar: 'bg-rose-500', icon: AlertCircle },
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-white">Smart Budgets</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Monitor planned vs actual spending with deduplicated threshold alerts (80% & 100%)
          </p>
        </div>
        <div className="flex items-center gap-2">
          <input type="month" className="input py-1.5 w-auto" value={month} onChange={(e) => setMonth(e.target.value)} />
          <button onClick={openCreate} className="btn-primary">
            <Plus className="h-4 w-4" /> New Budget
          </button>
        </div>
      </div>

      {budgets.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={Wallet}
            title={`No budgets for ${month}`}
            description="Create an overall monthly limit or category-specific budgets to control spending and unlock alerts."
            action={<button onClick={openCreate} className="btn-primary text-xs"><Plus className="h-3.5 w-3.5" /> Create Budget</button>}
          />
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {budgets.map((b) => {
              const meta = statusMeta[b.status] || statusMeta.safe;
              const Icon = meta.icon;
              const pct = Math.min(100, Number(b.utilization_percent));
              return (
                <div key={b.id} className="card p-5 flex flex-col justify-between gap-4">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-slate-900 dark:text-white">{b.name}</h3>
                        <p className="text-xs text-slate-500 dark:text-slate-400">{b.category_name}</p>
                      </div>
                      <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium ${meta.cls}`}>
                        <Icon className="h-3 w-3" /> {meta.label}
                      </span>
                    </div>

                    <div className="mt-4 flex items-baseline justify-between">
                      <span className="text-xl font-semibold text-slate-900 dark:text-white tabular-nums">
                        {formatCurrency(b.spent, currency)}
                      </span>
                      <span className="text-xs text-slate-500 tabular-nums">
                        of {formatCurrency(b.amount, currency)}
                      </span>
                    </div>
                    <div className="h-2.5 rounded-full bg-slate-100 dark:bg-slate-800 mt-2 overflow-hidden">
                      <div className={`h-full rounded-full transition-all ${meta.bar}`} style={{ width: `${pct}%` }} />
                    </div>
                    <div className="flex justify-between text-xs mt-1.5 text-slate-500">
                      <span>{Number(b.utilization_percent).toFixed(1)}% used</span>
                      <span className={Number(b.remaining) < 0 ? 'text-rose-600 font-medium' : 'text-emerald-600 font-medium'}>
                        {Number(b.remaining) < 0 ? 'Over by ' : 'Remaining: '}
                        {formatCurrency(Math.abs(b.remaining), currency)}
                      </span>
                    </div>

                    {b.suggestion_note && (
                      <div className="mt-3 rounded-lg bg-sky-50 dark:bg-sky-500/10 border border-sky-200/70 dark:border-sky-500/20 p-2.5 text-[11px] text-sky-800 dark:text-sky-300 flex gap-2">
                        <Lightbulb className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                        <span>{b.suggestion_note}</span>
                      </div>
                    )}
                  </div>

                  <div className="flex justify-end gap-1 pt-2 border-t border-slate-100 dark:border-[#242e3b]">
                    <button onClick={() => openEdit(b)} className="btn-secondary py-1 px-2.5 text-xs"><Pencil className="h-3 w-3" /> Edit</button>
                    <button onClick={() => setDeleteTarget(b)} className="btn-secondary py-1 px-2.5 text-xs text-rose-600"><Trash2 className="h-3 w-3" /></button>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="card p-5">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-4">Planned vs Actual Spending</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.2)" vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                  <Tooltip formatter={(val) => formatCurrency(val, currency)} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Planned" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Actual" fill="#10b981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editing ? 'Edit Budget' : 'Create Budget'}>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="label">Budget name</label>
            <input className="input" placeholder="Monthly Overall, Groceries, Dining..." value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Limit ({currency})</label>
              <input type="number" step="0.01" min="0.01" className="input" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} required />
            </div>
            <div>
              <label className="label">Month</label>
              <input type="month" className="input" value={form.month} onChange={(e) => setForm({ ...form, month: e.target.value })} required />
            </div>
          </div>
          <div>
            <label className="label">Category (blank = overall monthly budget)</label>
            <select className="input" value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })}>
              <option value="">All expenses (Overall)</option>
              {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Budget</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        title="Delete budget"
        message={`Remove budget "${deleteTarget?.name}"?`}
      />
    </div>
  );
}
