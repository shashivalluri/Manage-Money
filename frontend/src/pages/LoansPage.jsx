import React, { useCallback, useEffect, useState } from 'react';
import { Plus, Landmark, Trash2, CreditCard, Info } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/AppContext';
import { formatCurrency, formatShortDate, todayISO } from '../utils/format';
import { Modal } from '../components/ui/Modal';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { EmptyState, StatCard } from '../components/ui/Common';

export function LoansPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const currency = user?.currency || 'USD';

  const [items, setItems] = useState([]);
  const [summary, setSummary] = useState({ total_principal: 0, total_outstanding: 0, total_monthly_emi: 0, active_count: 0 });
  const [modalOpen, setModalOpen] = useState(false);
  const [repayLoan, setRepayLoan] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [form, setForm] = useState({
    name: '',
    lender: '',
    loan_type: 'personal',
    principal_amount: '',
    outstanding_balance: '',
    interest_rate: '8.5',
    tenure_months: 24,
    start_date: todayISO(),
    next_due_date: '',
  });
  const [repayForm, setRepayForm] = useState({ amount: '', payment_date: todayISO(), note: '' });

  const loadLoans = useCallback(async () => {
    const { data } = await api.get('/loans');
    setItems(data.items);
    setSummary(data.summary);
  }, []);

  useEffect(() => { loadLoans(); }, [loadLoans]);

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      await api.post('/loans', {
        ...form,
        principal_amount: Number(form.principal_amount),
        outstanding_balance: form.outstanding_balance !== '' ? Number(form.outstanding_balance) : null,
        interest_rate: Number(form.interest_rate || 0),
        tenure_months: Number(form.tenure_months || 12),
        next_due_date: form.next_due_date || null,
      });
      toast('Loan record added.');
      setModalOpen(false);
      loadLoans();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleRepay = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/loans/${repayLoan.id}/repayments`, {
        amount: Number(repayForm.amount),
        payment_date: repayForm.payment_date,
        note: repayForm.note,
      });
      toast('Repayment recorded and outstanding balance updated.');
      setRepayLoan(null);
      loadLoans();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleDelete = async () => {
    try {
      await api.delete(`/loans/${deleteTarget.id}`);
      toast('Loan deleted.');
      setDeleteTarget(null);
      loadLoans();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-white">Debt & Loan Management</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Track principal, interest rates, EMIs, and repayment progress
          </p>
        </div>
        <button onClick={() => setModalOpen(true)} className="btn-primary">
          <Plus className="h-4 w-4" /> Add Loan
        </button>
      </div>

      <div className="rounded-lg bg-slate-100 dark:bg-slate-800/70 border border-slate-200 dark:border-slate-700 p-3 flex gap-2 text-xs text-slate-600 dark:text-slate-300">
        <Info className="h-4 w-4 shrink-0 mt-0.5 text-slate-500" />
        <span>All liabilities shown here are <strong>manually entered records</strong> and are not synced from external banks or credit bureaus.</span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard label="Total Outstanding Debt" value={formatCurrency(summary.total_outstanding, currency)} sub={`${summary.active_count} active loan(s)`} icon={Landmark} accent="rose" />
        <StatCard label="Total Monthly EMI" value={formatCurrency(summary.total_monthly_emi, currency)} sub="Scheduled monthly obligation" icon={CreditCard} accent="amber" />
        <StatCard label="Original Principal" value={formatCurrency(summary.total_principal, currency)} sub="Combined loan amount" icon={Landmark} accent="slate" />
      </div>

      {items.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={Landmark}
            title="No loans recorded"
            description="Record personal, education, auto, or home loans to track payoff schedules and EMI obligations."
            action={<button onClick={() => setModalOpen(true)} className="btn-primary text-xs"><Plus className="h-3.5 w-3.5" /> Add Loan</button>}
          />
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {items.map((l) => (
            <div key={l.id} className="card p-5 space-y-4">
              <div className="flex items-start justify-between">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-white">{l.name}</h3>
                  <p className="text-xs text-slate-500">{l.lender} · {l.loan_type.replace('_', ' ')} · {l.interest_rate}% APR</p>
                </div>
                <span className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                  l.status === 'paid_off'
                    ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                    : 'bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300'
                }`}>
                  {l.status === 'paid_off' ? 'Paid Off' : 'Active'}
                </span>
              </div>

              <div>
                <div className="flex justify-between text-xs mb-1">
                  <span className="text-slate-500">Repaid: {formatCurrency(l.amount_paid, currency)} ({Number(l.progress_percent).toFixed(1)}%)</span>
                  <span className="font-semibold text-slate-900 dark:text-white">Remaining: {formatCurrency(l.outstanding_balance, currency)}</span>
                </div>
                <div className="h-2.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                  <div className="h-full rounded-full bg-emerald-500" style={{ width: `${Math.min(100, Number(l.progress_percent))}%` }} />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 text-xs bg-slate-50 dark:bg-[#12171e] rounded-lg p-3">
                <div>
                  <div className="text-slate-500">EMI</div>
                  <div className="font-semibold text-slate-900 dark:text-white">{formatCurrency(l.emi_amount, currency)}</div>
                </div>
                <div>
                  <div className="text-slate-500">Principal</div>
                  <div className="font-semibold text-slate-900 dark:text-white">{formatCurrency(l.principal_amount, currency)}</div>
                </div>
                <div>
                  <div className="text-slate-500">Next Due</div>
                  <div className="font-semibold text-slate-900 dark:text-white">{l.next_due_date ? formatShortDate(l.next_due_date) : '—'}</div>
                </div>
              </div>

              <div className="flex gap-2">
                {l.status === 'active' && (
                  <button
                    onClick={() => { setRepayLoan(l); setRepayForm({ amount: l.emi_amount, payment_date: todayISO(), note: '' }); }}
                    className="btn-primary flex-1 text-xs py-1.5"
                  >
                    Record Payment
                  </button>
                )}
                <button onClick={() => setDeleteTarget(l)} className="btn-secondary text-xs py-1.5 px-2.5 text-rose-600">
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Add Loan / Liability">
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Loan name</label>
              <input className="input" placeholder="Education Loan" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </div>
            <div>
              <label className="label">Lender</label>
              <input className="input" placeholder="Bank / Institution" value={form.lender} onChange={(e) => setForm({ ...form, lender: e.target.value })} required />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Principal ({currency})</label>
              <input type="number" step="0.01" min="1" className="input" value={form.principal_amount} onChange={(e) => setForm({ ...form, principal_amount: e.target.value })} required />
            </div>
            <div>
              <label className="label">Outstanding balance (opt.)</label>
              <input type="number" step="0.01" min="0" className="input" value={form.outstanding_balance} onChange={(e) => setForm({ ...form, outstanding_balance: e.target.value })} />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="label">APR (%)</label>
              <input type="number" step="0.01" min="0" className="input" value={form.interest_rate} onChange={(e) => setForm({ ...form, interest_rate: e.target.value })} />
            </div>
            <div>
              <label className="label">Tenure (mo)</label>
              <input type="number" min="1" className="input" value={form.tenure_months} onChange={(e) => setForm({ ...form, tenure_months: e.target.value })} />
            </div>
            <div>
              <label className="label">Type</label>
              <select className="input" value={form.loan_type} onChange={(e) => setForm({ ...form, loan_type: e.target.value })}>
                <option value="personal">Personal</option>
                <option value="education">Education</option>
                <option value="auto">Auto</option>
                <option value="home">Home</option>
                <option value="credit_card">Credit Card</option>
                <option value="other">Other</option>
              </select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Start date</label>
              <input type="date" className="input" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} required />
            </div>
            <div>
              <label className="label">Next due date</label>
              <input type="date" className="input" value={form.next_due_date} onChange={(e) => setForm({ ...form, next_due_date: e.target.value })} />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Loan</button>
          </div>
        </form>
      </Modal>

      <Modal open={!!repayLoan} onClose={() => setRepayLoan(null)} title={`Record Payment — ${repayLoan?.name}`} maxWidth="max-w-sm">
        <form onSubmit={handleRepay} className="space-y-4">
          <div>
            <label className="label">Payment amount ({currency})</label>
            <input type="number" step="0.01" min="0.01" className="input" value={repayForm.amount} onChange={(e) => setRepayForm({ ...repayForm, amount: e.target.value })} required />
          </div>
          <div>
            <label className="label">Date</label>
            <input type="date" className="input" value={repayForm.payment_date} onChange={(e) => setRepayForm({ ...repayForm, payment_date: e.target.value })} required />
          </div>
          <div>
            <label className="label">Note (optional)</label>
            <input className="input" value={repayForm.note} onChange={(e) => setRepayForm({ ...repayForm, note: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setRepayLoan(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Record</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog open={!!deleteTarget} onClose={() => setDeleteTarget(null)} onConfirm={handleDelete} title="Delete loan" message={`Delete "${deleteTarget?.name}" and its repayment history?`} />
    </div>
  );
}
