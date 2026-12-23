import React, { useCallback, useEffect, useState } from 'react';
import { ScanLine, UploadCloud, CheckCircle2, AlertTriangle, Trash2, FileText } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/AppContext';
import { formatCurrency, formatShortDate, todayISO } from '../utils/format';
import { EmptyState } from '../components/ui/Common';

export function ReceiptsPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const currency = user?.currency || 'USD';

  const [receipts, setReceipts] = useState([]);
  const [categories, setCategories] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [selected, setSelected] = useState(null);
  const [form, setForm] = useState({
    merchant: '',
    amount: '',
    transaction_date: todayISO(),
    category_id: '',
    payment_method: 'card',
    description: '',
  });

  const loadData = useCallback(async () => {
    const [rRes, cRes] = await Promise.all([
      api.get('/receipts'),
      api.get('/categories', { params: { type: 'expense' } }),
    ]);
    setReceipts(rRes.data);
    setCategories(cRes.data);
  }, []);

  useEffect(() => { loadData(); }, [loadData]);

  const selectForReview = (rec, catList = categories) => {
    setSelected(rec);
    setForm({
      merchant: rec.extracted_merchant || '',
      amount: rec.extracted_amount ?? '',
      transaction_date: rec.extracted_date || todayISO(),
      category_id: rec.suggested_category_id || catList[0]?.id || '',
      payment_method: 'card',
      description: `Receipt: ${rec.file_name}`,
    });
  };

  const handleUpload = async (file) => {
    if (!file) return;
    setUploading(true);
    const fd = new FormData();
    fd.append('file', file);
    try {
      const { data } = await api.post('/receipts/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      await loadData();
      selectForReview(data);
      if (data.status === 'duplicate') {
        toast('Duplicate receipt detected! Review carefully.', 'info');
      } else if (data.status === 'failed') {
        toast(data.error_message || 'OCR could not extract fields — please fill manually.', 'info');
      } else {
        toast('Receipt processed! Review and confirm to save expense.');
      }
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    } finally {
      setUploading(false);
    }
  };

  const handleConfirm = async (e) => {
    e.preventDefault();
    if (!selected) return;
    try {
      await api.post(`/receipts/${selected.id}/confirm`, {
        ...form,
        amount: Number(form.amount),
        category_id: Number(form.category_id),
      });
      toast('Expense saved from verified receipt!');
      setSelected(null);
      loadData();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleDelete = async (id) => {
    await api.delete(`/receipts/${id}`);
    if (selected?.id === id) setSelected(null);
    loadData();
    toast('Receipt removed.');
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900 dark:text-white">Smart Receipt Scanner</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Upload PDF or image receipts. Extracted values always require your review and confirmation before creating an expense.
        </p>
      </div>

      {/* Upload Dropzone */}
      <label className="card p-8 border-2 border-dashed border-slate-300 dark:border-slate-700 hover:border-emerald-500 transition-colors flex flex-col items-center justify-center text-center cursor-pointer">
        <div className="h-12 w-12 rounded-2xl bg-emerald-50 dark:bg-emerald-500/15 flex items-center justify-center mb-3">
          <UploadCloud className="h-6 w-6 text-emerald-600 dark:text-emerald-400" />
        </div>
        <div className="text-sm font-semibold text-slate-900 dark:text-white">
          {uploading ? 'Scanning receipt...' : 'Click to upload receipt (PDF, JPG, PNG, WEBP)'}
        </div>
        <p className="text-xs text-slate-500 mt-1">
          Text-based PDFs extract natively. Image OCR uses Tesseract-OCR or Gemini Vision API when configured.
        </p>
        <input
          type="file"
          className="hidden"
          accept=".pdf,image/jpeg,image/png,image/webp"
          disabled={uploading}
          onChange={(e) => { handleUpload(e.target.files?.[0]); e.target.value = ''; }}
        />
      </label>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* History */}
        <div className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Uploaded Receipts</h2>
          {receipts.length === 0 ? (
            <EmptyState icon={ScanLine} title="No receipts uploaded" description="Upload a receipt above to extract merchant, date, and amount." />
          ) : (
            <div className="space-y-2">
              {receipts.map((r) => (
                <div
                  key={r.id}
                  onClick={() => r.status !== 'confirmed' && selectForReview(r)}
                  className={`p-3 rounded-lg border text-xs flex items-center justify-between gap-2 transition-colors ${
                    selected?.id === r.id
                      ? 'border-emerald-500 bg-emerald-50/40 dark:bg-emerald-500/10'
                      : 'border-slate-200 dark:border-[#242e3b] hover:bg-slate-50 dark:hover:bg-[#1e2631]'
                  } ${r.status !== 'confirmed' ? 'cursor-pointer' : ''}`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <FileText className="h-4 w-4 text-slate-400 shrink-0" />
                    <div className="min-w-0">
                      <div className="font-medium text-slate-900 dark:text-white truncate">{r.file_name}</div>
                      <div className="text-[11px] text-slate-500">
                        {r.extracted_merchant || 'Unparsed'} · {r.extracted_amount ? formatCurrency(r.extracted_amount, currency) : 'No amount'} · {r.ocr_engine}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-medium capitalize ${
                      r.status === 'confirmed'
                        ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300'
                        : r.status === 'duplicate' || r.status === 'failed'
                        ? 'bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300'
                        : 'bg-sky-100 text-sky-700 dark:bg-sky-500/20 dark:text-sky-300'
                    }`}>
                      {r.status.replace('_', ' ')}
                    </span>
                    <button
                      onClick={(e) => { e.stopPropagation(); handleDelete(r.id); }}
                      className="text-slate-400 hover:text-rose-500"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Review & Confirm Panel */}
        <div className="card p-5 space-y-4">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Review & Confirm Transaction</h2>
          {!selected ? (
            <EmptyState icon={CheckCircle2} title="Select a receipt to review" description="Upload or click a pending receipt to verify its extracted fields before saving." />
          ) : (
            <form onSubmit={handleConfirm} className="space-y-3">
              {selected.error_message && (
                <div className="rounded-lg bg-amber-50 dark:bg-amber-500/10 border border-amber-200 dark:border-amber-500/30 p-3 text-xs text-amber-800 dark:text-amber-300 flex gap-2">
                  <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                  <span>{selected.error_message}</span>
                </div>
              )}
              <div>
                <label className="label">Merchant</label>
                <input className="input" value={form.merchant} onChange={(e) => setForm({ ...form, merchant: e.target.value })} required />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="label">Total amount ({currency})</label>
                  <input type="number" step="0.01" min="0.01" className="input" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} required />
                </div>
                <div>
                  <label className="label">Date</label>
                  <input type="date" className="input" value={form.transaction_date} onChange={(e) => setForm({ ...form, transaction_date: e.target.value })} required />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="label">Category</label>
                  <select className="input" value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })} required>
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
                  </select>
                </div>
              </div>
              {selected.raw_text && (
                <div>
                  <label className="label">Extracted OCR Text Preview</label>
                  <pre className="text-[11px] bg-slate-50 dark:bg-[#11161d] border border-slate-200 dark:border-[#242e3b] rounded-lg p-2.5 max-h-28 overflow-auto whitespace-pre-wrap">
                    {selected.raw_text}
                  </pre>
                </div>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setSelected(null)} className="btn-secondary">Cancel</button>
                <button type="submit" className="btn-primary">Confirm & Save Expense</button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
