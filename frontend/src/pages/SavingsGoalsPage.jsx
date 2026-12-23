import React, { useCallback, useEffect, useState } from 'react';
import { Plus, Target, Trash2, PiggyBank, Calendar, Info } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/AppContext';
import { formatCurrency, formatShortDate, todayISO } from '../utils/format';
import { Modal } from '../components/ui/Modal';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { EmptyState } from '../components/ui/Common';

export function SavingsGoalsPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const currency = user?.currency || 'USD';

  const [goals, setGoals] = useState([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [contribGoal, setContribGoal] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [form, setForm] = useState({
    name: '',
    category: 'emergency',
    target_amount: '',
    current_amount: '0',
    monthly_contribution: '',
    target_date: '',
    notes: '',
  });
  const [contribForm, setContribForm] = useState({
    amount: '',
    contribution_date: todayISO(),
    note: '',
  });

  const loadGoals = useCallback(async () => {
    const { data } = await api.get('/savings');
    setGoals(data);
  }, []);

  useEffect(() => { loadGoals(); }, [loadGoals]);

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      await api.post('/savings', {
        ...form,
        target_amount: Number(form.target_amount),
        current_amount: Number(form.current_amount || 0),
        monthly_contribution: Number(form.monthly_contribution || 0),
        target_date: form.target_date || null,
      });
      toast('Savings goal created.');
      setModalOpen(false);
      setForm({ name: '', category: 'emergency', target_amount: '', current_amount: '0', monthly_contribution: '', target_date: '', notes: '' });
      loadGoals();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleContribute = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/savings/${contribGoal.id}/contributions`, {
        amount: Number(contribForm.amount),
        contribution_date: contribForm.contribution_date,
        note: contribForm.note,
      });
      toast('Savings contribution allocated (not counted as an expense).');
      setContribGoal(null);
      setContribForm({ amount: '', contribution_date: todayISO(), note: '' });
      loadGoals();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleDelete = async () => {
    try {
      await api.delete(`/savings/${deleteTarget.id}`);
      toast('Goal deleted.');
      setDeleteTarget(null);
      loadGoals();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-white">Savings Goals</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Track emergency funds, travel, education, and personal milestones
          </p>
        </div>
        <button onClick={() => setModalOpen(true)} className="btn-primary">
          <Plus className="h-4 w-4" /> New Goal
        </button>
      </div>

      <div className="rounded-lg bg-emerald-50 dark:bg-emerald-500/10 border border-emerald-200/70 dark:border-emerald-500/20 p-3 flex gap-2.5 text-xs text-emerald-800 dark:text-emerald-300">
        <Info className="h-4 w-4 shrink-0 mt-0.5" />
        <span>
          <strong>No double-counting:</strong> Savings goal contributions are tracked as allocations from your balance — they are <strong>never</strong> recorded as expenses.
        </span>
      </div>

      {goals.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={Target}
            title="No savings goals yet"
            description="Create a goal like an Emergency Fund, Laptop, or Education fund and track progress automatically."
            action={<button onClick={() => setModalOpen(true)} className="btn-primary text-xs"><Plus className="h-3.5 w-3.5" /> Create Goal</button>}
          />
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {goals.map((g) => (
            <div key={g.id} className="card p-5 flex flex-col justify-between gap-4">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold text-slate-900 dark:text-white">{g.name}</h3>
                    <span className="text-[11px] capitalize text-slate-500">{g.category}</span>
                  </div>
                  <span className={`px-2 py-0.5 rounded-full text-[11px] font-medium capitalize ${
                    g.status === 'completed'
                      ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300'
                      : 'bg-sky-50 text-sky-700 dark:bg-sky-500/15 dark:text-sky-300'
                  }`}>
                    {g.status}
                  </span>
                </div>

                <div className="mt-4 flex items-baseline justify-between">
                  <span className="text-xl font-semibold text-slate-900 dark:text-white tabular-nums">
                    {formatCurrency(g.current_amount, currency)}
                  </span>
                  <span className="text-xs text-slate-500 tabular-nums">
                    / {formatCurrency(g.target_amount, currency)}
                  </span>
                </div>
                <div className="h-2.5 rounded-full bg-slate-100 dark:bg-slate-800 mt-2 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-emerald-500 transition-all"
                    style={{ width: `${Math.min(100, Number(g.progress_percent))}%` }}
                  />
                </div>
                <div className="flex justify-between text-xs text-slate-500 mt-1.5">
                  <span>{Number(g.progress_percent).toFixed(1)}% saved</span>
                  <span>{formatCurrency(g.remaining_amount, currency)} left</span>
                </div>

                <div className="mt-3 pt-3 border-t border-slate-100 dark:border-[#242e3b] space-y-1 text-xs text-slate-500 dark:text-slate-400">
                  <div className="flex justify-between">
                    <span>Monthly contribution</span>
                    <span className="font-medium text-slate-800 dark:text-slate-200">{formatCurrency(g.monthly_contribution, currency)}</span>
                  </div>
                  {g.target_date && (
                    <div className="flex justify-between">
                      <span className="flex items-center gap-1"><Calendar className="h-3 w-3" /> Target date</span>
                      <span className="font-medium text-slate-800 dark:text-slate-200">{formatShortDate(g.target_date)}</span>
                    </div>
                  )}
                  {g.estimated_completion_date && (
                    <div className="flex justify-between">
                      <span>Est. completion</span>
                      <span className="font-medium text-emerald-600 dark:text-emerald-400">{formatShortDate(g.estimated_completion_date)}</span>
                    </div>
                  )}
                </div>
              </div>

              <div className="flex gap-2">
                <button
                  onClick={() => { setContribGoal(g); setContribForm({ amount: g.monthly_contribution || '', contribution_date: todayISO(), note: '' }); }}
                  className="btn-primary flex-1 text-xs py-1.5"
                >
                  <PiggyBank className="h-3.5 w-3.5" /> Add Savings
                </button>
                <button onClick={() => setDeleteTarget(g)} className="btn-secondary text-xs py-1.5 px-2.5 text-rose-600">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Create Savings Goal">
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Goal name</label>
              <input className="input" placeholder="Emergency Fund" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </div>
            <div>
              <label className="label">Category</label>
              <select className="input" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                <option value="emergency">Emergency Fund</option>
                <option value="technology">Laptop / Tech</option>
                <option value="education">Education</option>
                <option value="travel">Travel</option>
                <option value="home">Home</option>
                <option value="personal">Personal</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Target amount ({currency})</label>
              <input type="number" step="0.01" min="1" className="input" value={form.target_amount} onChange={(e) => setForm({ ...form, target_amount: e.target.value })} required />
            </div>
            <div>
              <label className="label">Starting amount</label>
              <input type="number" step="0.01" min="0" className="input" value={form.current_amount} onChange={(e) => setForm({ ...form, current_amount: e.target.value })} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Monthly contribution</label>
              <input type="number" step="0.01" min="0" className="input" value={form.monthly_contribution} onChange={(e) => setForm({ ...form, monthly_contribution: e.target.value })} />
            </div>
            <div>
              <label className="label">Target date (optional)</label>
              <input type="date" className="input" value={form.target_date} onChange={(e) => setForm({ ...form, target_date: e.target.value })} />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Create Goal</button>
          </div>
        </form>
      </Modal>

      <Modal open={!!contribGoal} onClose={() => setContribGoal(null)} title={`Add to ${contribGoal?.name}`} maxWidth="max-w-sm">
        <form onSubmit={handleContribute} className="space-y-4">
          <div>
            <label className="label">Amount ({currency})</label>
            <input type="number" step="0.01" min="0.01" className="input" value={contribForm.amount} onChange={(e) => setContribForm({ ...contribForm, amount: e.target.value })} required />
          </div>
          <div>
            <label className="label">Date</label>
            <input type="date" className="input" value={contribForm.contribution_date} onChange={(e) => setContribForm({ ...contribForm, contribution_date: e.target.value })} required />
          </div>
          <div>
            <label className="label">Note (optional)</label>
            <input className="input" value={contribForm.note} onChange={(e) => setContribForm({ ...contribForm, note: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setContribGoal(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Add Savings</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        title="Delete savings goal"
        message={`Delete "${deleteTarget?.name}" and its contribution history?`}
      />
    </div>
  );
}
