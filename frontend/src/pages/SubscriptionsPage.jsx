import React, { useCallback, useEffect, useState } from 'react';
import { Plus, Repeat, Trash2, Calendar, FastForward } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/AppContext';
import { formatCurrency, formatShortDate, todayISO } from '../utils/format';
import { Modal } from '../components/ui/Modal';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { EmptyState, StatCard } from '../components/ui/Common';

export function SubscriptionsPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const currency = user?.currency || 'USD';

  const [items, setItems] = useState([]);
  const [summary, setSummary] = useState({ active_count: 0, cancelled_count: 0, monthly_total: 0, annual_total: 0 });
  const [modalOpen, setModalOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [form, setForm] = useState({
    name: '',
    provider: '',
    amount: '',
    billing_cycle: 'monthly',
    next_payment_date: todayISO(),
    reminder_days_before: 3,
    notes: '',
  });

  const loadSubs = useCallback(async () => {
    const { data } = await api.get('/subscriptions');
    setItems(data.items);
    setSummary(data.summary);
  }, []);

  useEffect(() => { loadSubs(); }, [loadSubs]);

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      await api.post('/subscriptions', {
        ...form,
        amount: Number(form.amount),
        reminder_days_before: Number(form.reminder_days_before),
      });
      toast('Subscription added.');
      setModalOpen(false);
      setForm({ name: '', provider: '', amount: '', billing_cycle: 'monthly', next_payment_date: todayISO(), reminder_days_before: 3, notes: '' });
      loadSubs();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const toggleStatus = async (s) => {
    const next = s.status === 'active' ? 'cancelled' : 'active';
    try {
      await api.put(`/subscriptions/${s.id}`, { status: next });
      toast(`Subscription marked ${next}.`);
      loadSubs();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const advanceCycle = async (s) => {
    try {
      await api.post(`/subscriptions/${s.id}/advance-cycle`);
      toast('Next billing date advanced.');
      loadSubs();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleDelete = async () => {
    try {
      await api.delete(`/subscriptions/${deleteTarget.id}`);
      toast('Subscription deleted.');
      setDeleteTarget(null);
      loadSubs();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-white">Subscriptions & Recurring Bills</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Manually tracked recurring services and bills — no bank credentials required
          </p>
        </div>
        <button onClick={() => setModalOpen(true)} className="btn-primary">
          <Plus className="h-4 w-4" /> Add Subscription
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard label="Monthly Equivalent" value={formatCurrency(summary.monthly_total, currency)} sub={`${summary.active_count} active`} icon={Repeat} accent="emerald" />
        <StatCard label="Projected Annual Cost" value={formatCurrency(summary.annual_total, currency)} sub="Active recurring bills" icon={Calendar} accent="sky" />
        <StatCard label="Cancelled Services" value={summary.cancelled_count} sub="Tracked for history" icon={Trash2} accent="slate" />
      </div>

      <div className="card overflow-hidden">
        {items.length === 0 ? (
          <EmptyState
            icon={Repeat}
            title="No subscriptions tracked"
            description="Add monthly or annual bills like streaming, internet, or rent to receive renewal reminders."
            action={<button onClick={() => setModalOpen(true)} className="btn-primary text-xs"><Plus className="h-3.5 w-3.5" /> Add Subscription</button>}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-[#12171e] border-b border-slate-200/70 dark:border-[#242e3b]">
                <tr className="text-left text-xs font-medium text-slate-500">
                  <th className="px-4 py-3">Service</th>
                  <th className="px-4 py-3">Cycle</th>
                  <th className="px-4 py-3">Next Due</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Amount</th>
                  <th className="px-4 py-3 text-right">Monthly Eq.</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-[#242e3b]">
                {items.map((s) => (
                  <tr key={s.id} className="hover:bg-slate-50/70 dark:hover:bg-[#1d242e]">
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900 dark:text-white">{s.name}</div>
                      {s.provider && <div className="text-xs text-slate-500">{s.provider}</div>}
                    </td>
                    <td className="px-4 py-3 text-xs capitalize text-slate-600 dark:text-slate-300">{s.billing_cycle}</td>
                    <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300">{formatShortDate(s.next_payment_date)}</td>
                    <td className="px-4 py-3">
                      <span className={`px-2 py-0.5 rounded-full text-[11px] font-medium capitalize ${
                        s.status === 'active'
                          ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300'
                          : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
                      }`}>
                        {s.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right font-semibold tabular-nums">{formatCurrency(s.amount, currency)}</td>
                    <td className="px-4 py-3 text-right text-xs text-slate-500 tabular-nums">{formatCurrency(s.monthly_equivalent, currency)}</td>
                    <td className="px-4 py-3 text-right whitespace-nowrap space-x-1">
                      {s.status === 'active' && (
                        <button onClick={() => advanceCycle(s)} className="btn-secondary py-1 px-2 text-xs" title="Advance to next billing cycle">
                          <FastForward className="h-3 w-3" />
                        </button>
                      )}
                      <button onClick={() => toggleStatus(s)} className="btn-secondary py-1 px-2.5 text-xs">
                        {s.status === 'active' ? 'Cancel' : 'Reactivate'}
                      </button>
                      <button onClick={() => setDeleteTarget(s)} className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Add Subscription">
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Name</label>
              <input className="input" placeholder="Netflix, Gym, Rent..." value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </div>
            <div>
              <label className="label">Provider (optional)</label>
              <input className="input" placeholder="Company" value={form.provider} onChange={(e) => setForm({ ...form, provider: e.target.value })} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Amount ({currency})</label>
              <input type="number" step="0.01" min="0.01" className="input" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} required />
            </div>
            <div>
              <label className="label">Billing cycle</label>
              <select className="input" value={form.billing_cycle} onChange={(e) => setForm({ ...form, billing_cycle: e.target.value })}>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
                <option value="quarterly">Quarterly</option>
                <option value="annual">Annual</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Next payment date</label>
              <input type="date" className="input" value={form.next_payment_date} onChange={(e) => setForm({ ...form, next_payment_date: e.target.value })} required />
            </div>
            <div>
              <label className="label">Remind days before</label>
              <input type="number" min="0" max="30" className="input" value={form.reminder_days_before} onChange={(e) => setForm({ ...form, reminder_days_before: e.target.value })} />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog open={!!deleteTarget} onClose={() => setDeleteTarget(null)} onConfirm={handleDelete} title="Delete subscription" message={`Delete "${deleteTarget?.name}"?`} />
    </div>
  );
}
