import React, { useCallback, useEffect, useState } from 'react';
import {
  Plus,
  Search,
  Pencil,
  Trash2,
  TrendingDown,
  Sparkles,
  AlertTriangle,
  Paperclip,
  Tag,
} from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/AppContext';
import { formatCurrency, formatShortDate, todayISO } from '../utils/format';
import { Modal } from '../components/ui/Modal';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { EmptyState, ErrorState } from '../components/ui/Common';

const EMPTY_FORM = {
  merchant: '',
  category_id: '',
  amount: '',
  payment_method: 'card',
  transaction_date: todayISO(),
  description: '',
  notes: '',
};

export function ExpensesPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const currency = user?.currency || 'USD';

  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [categories, setCategories] = useState([]);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [onlyAnomalies, setOnlyAnomalies] = useState(false);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [predictionHint, setPredictionHint] = useState(null);
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);

  const [catModalOpen, setCatModalOpen] = useState(false);
  const [newCat, setNewCat] = useState({ name: '', color: '#059669' });

  const loadCategories = useCallback(async () => {
    const { data } = await api.get('/categories', { params: { type: 'expense' } });
    setCategories(data);
  }, []);

  const loadExpenses = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = { page, page_size: 15 };
      if (search.trim()) params.search = search.trim();
      if (categoryFilter) params.category_id = categoryFilter;
      if (onlyAnomalies) params.only_anomalies = true;
      if (dateFrom) params.date_from = dateFrom;
      if (dateTo) params.date_to = dateTo;
      const { data } = await api.get('/expenses', { params });
      setItems(data.items);
      setTotal(data.total);
      setTotalPages(data.total_pages);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [page, search, categoryFilter, onlyAnomalies, dateFrom, dateTo]);

  useEffect(() => { loadCategories(); }, [loadCategories]);
  useEffect(() => { loadExpenses(); }, [loadExpenses]);

  const handlePredict = async () => {
    if (!form.merchant.trim()) return;
    try {
      const { data } = await api.post('/expenses/predict-category', {
        merchant: form.merchant,
        description: form.description,
      });
      if (data.category_id) {
        setForm((f) => ({ ...f, category_id: data.category_id }));
        setPredictionHint(data);
      }
    } catch {
      // ignore
    }
  };

  const openCreate = () => {
    setEditing(null);
    setPredictionHint(null);
    setForm({ ...EMPTY_FORM, category_id: '' });
    setModalOpen(true);
  };

  const openEdit = (item) => {
    setEditing(item);
    setPredictionHint(null);
    setForm({
      merchant: item.merchant,
      category_id: item.category_id,
      amount: item.amount,
      payment_method: item.payment_method,
      transaction_date: item.transaction_date,
      description: item.description || '',
      notes: item.notes || '',
    });
    setModalOpen(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        ...form,
        category_id: form.category_id ? Number(form.category_id) : null,
        amount: Number(form.amount),
      };
      if (editing) {
        await api.put(`/expenses/${editing.id}`, payload);
        toast('Expense updated. Future auto-categorization learns from any category change.');
      } else {
        const { data } = await api.post('/expenses', payload);
        toast(data.is_anomaly ? 'Expense added (flagged as unusual spending).' : 'Expense recorded.');
      }
      setModalOpen(false);
      loadExpenses();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleAttachment = async (expenseId, file) => {
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      await api.post(`/expenses/${expenseId}/attachment`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      toast('Attachment uploaded.');
      loadExpenses();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleCreateCategory = async (e) => {
    e.preventDefault();
    try {
      await api.post('/categories', { name: newCat.name, type: 'expense', color: newCat.color });
      toast('Custom category created.');
      setNewCat({ name: '', color: '#059669' });
      setCatModalOpen(false);
      loadCategories();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.delete(`/expenses/${deleteTarget.id}`);
      toast('Expense deleted.');
      setDeleteTarget(null);
      loadExpenses();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const pageSum = items.reduce((acc, r) => acc + Number(r.amount || 0), 0);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-white">Expense Management</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Smart categorization learns from your corrections · {total} expenses recorded
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => setCatModalOpen(true)} className="btn-secondary">
            <Tag className="h-4 w-4" /> Custom Category
          </button>
          <button onClick={openCreate} className="btn-primary">
            <Plus className="h-4 w-4" /> Add Expense
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-center">
        <div className="relative">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            className="input pl-9"
            placeholder="Search merchant or notes..."
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
          />
        </div>
        <select className="input" value={categoryFilter} onChange={(e) => { setCategoryFilter(e.target.value); setPage(1); }}>
          <option value="">All categories</option>
          {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <input type="date" className="input" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setPage(1); }} />
        <input type="date" className="input" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setPage(1); }} />
        <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 cursor-pointer">
          <input
            type="checkbox"
            checked={onlyAnomalies}
            onChange={(e) => { setOnlyAnomalies(e.target.checked); setPage(1); }}
            className="rounded border-slate-300 text-emerald-600 focus:ring-emerald-500"
          />
          Only unusual spending
        </label>
      </div>

      {error && <ErrorState message={error} onRetry={loadExpenses} />}

      <div className="card overflow-hidden">
        {!loading && items.length === 0 ? (
          <EmptyState
            icon={TrendingDown}
            title="No expenses found"
            description="Add an expense manually or leave the category blank to let ML auto-categorize it."
            action={<button onClick={openCreate} className="btn-primary text-xs"><Plus className="h-3.5 w-3.5" /> Add Expense</button>}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 dark:bg-[#12171e] border-b border-slate-200/70 dark:border-[#242e3b]">
                <tr className="text-left text-xs font-medium text-slate-500 dark:text-slate-400">
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Merchant</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Method</th>
                  <th className="px-4 py-3 text-right">Amount</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-[#242e3b]">
                {items.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-50/70 dark:hover:bg-[#1d242e] transition-colors">
                    <td className="px-4 py-3 text-xs text-slate-500 dark:text-slate-400 whitespace-nowrap">
                      {formatShortDate(item.transaction_date)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900 dark:text-white flex items-center gap-1.5">
                        {item.merchant}
                        {item.is_anomaly && (
                          <span
                            title={item.anomaly_reason || 'Unusual expense'}
                            className="inline-flex items-center gap-1 rounded bg-amber-50 dark:bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium text-amber-700 dark:text-amber-300"
                          >
                            <AlertTriangle className="h-3 w-3" /> Unusual
                          </span>
                        )}
                      </div>
                      {(item.description || item.notes) && (
                        <div className="text-xs text-slate-500 truncate max-w-xs">{item.description || item.notes}</div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-xs font-medium text-slate-700 dark:text-slate-200">
                        <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: item.category?.color || '#64748b' }} />
                        {item.category?.name || 'Other'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 dark:text-slate-300 capitalize">
                      {item.payment_method.replace('_', ' ')}
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-slate-900 dark:text-white tabular-nums whitespace-nowrap">
                      -{formatCurrency(item.amount, currency)}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      {item.attachment_url ? (
                        <a
                          href={item.attachment_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex p-1.5 rounded-lg text-emerald-600 hover:bg-emerald-50 dark:hover:bg-emerald-500/10"
                          title="View attachment"
                        >
                          <Paperclip className="h-3.5 w-3.5" />
                        </a>
                      ) : (
                        <label className="inline-flex p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer" title="Attach file">
                          <Paperclip className="h-3.5 w-3.5" />
                          <input type="file" className="hidden" accept="image/*,.pdf" onChange={(e) => handleAttachment(item.id, e.target.files?.[0])} />
                        </label>
                      )}
                      <button onClick={() => openEdit(item)} className="p-1.5 rounded-lg text-slate-400 hover:text-emerald-600 hover:bg-slate-100 dark:hover:bg-slate-800 ml-0.5" title="Edit">
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button onClick={() => setDeleteTarget(item)} className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-slate-100 dark:hover:bg-slate-800 ml-0.5" title="Delete">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {items.length > 0 && (
          <div className="px-4 py-3 border-t border-slate-100 dark:border-[#242e3b] flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
            <div>Page total: <span className="font-semibold text-slate-900 dark:text-white">{formatCurrency(pageSum, currency)}</span></div>
            <div className="flex items-center gap-2">
              <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="btn-secondary py-1 px-2.5 text-xs">Prev</button>
              <span>Page {page} of {totalPages}</span>
              <button disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className="btn-secondary py-1 px-2.5 text-xs">Next</button>
            </div>
          </div>
        )}
      </div>

      {/* Add/Edit Modal */}
      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editing ? 'Edit Expense' : 'Add Expense'}>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="label">Merchant / Payee</label>
            <div className="flex gap-2">
              <input className="input flex-1" placeholder="Whole Foods, Uber, Netflix..." value={form.merchant} onChange={(e) => setForm({ ...form, merchant: e.target.value })} required />
              <button type="button" onClick={handlePredict} className="btn-secondary text-xs shrink-0" title="Suggest category using ML & rules">
                <Sparkles className="h-3.5 w-3.5 text-emerald-600" /> Auto-tag
              </button>
            </div>
            {predictionHint && (
              <p className="text-[11px] text-emerald-600 dark:text-emerald-400 mt-1">
                Suggested: <strong>{predictionHint.category_name}</strong> ({predictionHint.method.replace('_', ' ')}, {(predictionHint.confidence * 100).toFixed(0)}% confidence)
              </p>
            )}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Amount ({currency})</label>
              <input type="number" step="0.01" min="0.01" className="input" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} required />
            </div>
            <div>
              <label className="label">Date</label>
              <input type="date" className="input" value={form.transaction_date} onChange={(e) => setForm({ ...form, transaction_date: e.target.value })} required />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Category (blank = auto)</label>
              <select className="input" value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })}>
                <option value="">Auto-categorize</option>
                {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
            <div>
              <label className="label">Payment method</label>
              <select className="input" value={form.payment_method} onChange={(e) => setForm({ ...form, payment_method: e.target.value })}>
                <option value="card">Card</option>
                <option value="cash">Cash</option>
                <option value="upi">UPI / Instant</option>
                <option value="bank_transfer">Bank Transfer</option>
                <option value="wallet">Digital Wallet</option>
              </select>
            </div>
          </div>
          <div>
            <label className="label">Description</label>
            <input className="input" placeholder="Short summary" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </div>
          <div>
            <label className="label">Notes (optional)</label>
            <textarea className="input" rows={2} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary" disabled={saving}>{saving ? 'Saving...' : 'Save Expense'}</button>
          </div>
        </form>
      </Modal>

      {/* Custom Category Modal */}
      <Modal open={catModalOpen} onClose={() => setCatModalOpen(false)} title="Create Custom Category" maxWidth="max-w-sm">
        <form onSubmit={handleCreateCategory} className="space-y-4">
          <div>
            <label className="label">Category name</label>
            <input className="input" placeholder="e.g., Pet Care, Side Hustle" value={newCat.name} onChange={(e) => setNewCat({ ...newCat, name: e.target.value })} required />
          </div>
          <div>
            <label className="label">Color badge</label>
            <input type="color" className="h-9 w-full rounded-lg border border-slate-200 dark:border-slate-700 cursor-pointer" value={newCat.color} onChange={(e) => setNewCat({ ...newCat, color: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCatModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Create</button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={!!deleteTarget}
        onClose={() => setDeleteTarget(null)}
        onConfirm={handleDelete}
        title="Delete expense"
        message={`Delete "${deleteTarget?.merchant}" (${formatCurrency(deleteTarget?.amount, currency)})?`}
      />
    </div>
  );
}
