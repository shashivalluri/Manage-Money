import React, { useCallback, useEffect, useState } from 'react';
import { FileBarChart2, Download, Trash2, FileSpreadsheet, FileText } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/AppContext';
import { formatCurrency, formatShortDate, todayISO } from '../utils/format';
import { EmptyState } from '../components/ui/Common';

export function ReportsPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const currency = user?.currency || 'USD';

  const firstOfMonth = `${todayISO().slice(0, 7)}-01`;
  const [reports, setReports] = useState([]);
  const [generating, setGenerating] = useState(false);
  const [form, setForm] = useState({
    report_type: 'monthly',
    format: 'pdf',
    date_from: firstOfMonth,
    date_to: todayISO(),
    title: '',
  });

  const loadReports = useCallback(async () => {
    const { data } = await api.get('/reports');
    setReports(data);
  }, []);

  useEffect(() => { loadReports(); }, [loadReports]);

  const handleGenerate = async (e) => {
    e.preventDefault();
    setGenerating(true);
    try {
      await api.post('/reports/generate', {
        ...form,
        title: form.title.trim() || null,
      });
      toast('Financial report generated!');
      setForm((f) => ({ ...f, title: '' }));
      loadReports();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    } finally {
      setGenerating(false);
    }
  };

  const handleDownload = async (r) => {
    try {
      const res = await api.get(`/reports/${r.id}/download`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = `manage_money_${r.report_type}_${r.date_from}.${r.format}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleDelete = async (id) => {
    await api.delete(`/reports/${id}`);
    loadReports();
    toast('Report deleted.');
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900 dark:text-white">Financial Reports</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Generate downloadable PDF, Excel, and CSV reports with charts and transaction details
        </p>
      </div>

      <form onSubmit={handleGenerate} className="card p-5 space-y-4">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Generate New Report</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          <div>
            <label className="label">Report type</label>
            <select className="input" value={form.report_type} onChange={(e) => setForm({ ...form, report_type: e.target.value })}>
              <option value="monthly">Monthly Summary</option>
              <option value="annual">Annual Summary</option>
              <option value="income">Income Report</option>
              <option value="expense">Expense Report</option>
              <option value="category">Category Report</option>
              <option value="savings">Savings Report</option>
              <option value="budget">Budget Performance</option>
            </select>
          </div>
          <div>
            <label className="label">Format</label>
            <select className="input" value={form.format} onChange={(e) => setForm({ ...form, format: e.target.value })}>
              <option value="pdf">PDF (with chart)</option>
              <option value="xlsx">Excel (.xlsx)</option>
              <option value="csv">CSV (.csv)</option>
            </select>
          </div>
          <div>
            <label className="label">From date</label>
            <input type="date" className="input" value={form.date_from} onChange={(e) => setForm({ ...form, date_from: e.target.value })} required />
          </div>
          <div>
            <label className="label">To date</label>
            <input type="date" className="input" value={form.date_to} onChange={(e) => setForm({ ...form, date_to: e.target.value })} required />
          </div>
          <div className="flex items-end">
            <button type="submit" className="btn-primary w-full" disabled={generating}>
              {generating ? 'Generating...' : 'Generate Report'}
            </button>
          </div>
        </div>
      </form>

      <div className="card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 dark:border-[#242e3b]">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Generated Report History</h2>
        </div>
        {reports.length === 0 ? (
          <EmptyState icon={FileBarChart2} title="No reports generated yet" description="Use the generator above to export your real financial data as PDF, Excel, or CSV." />
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-[#242e3b]">
            {reports.map((r) => (
              <div key={r.id} className="px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div className="flex items-start gap-3">
                  <div className="h-9 w-9 rounded-lg bg-emerald-50 dark:bg-emerald-500/15 flex items-center justify-center shrink-0">
                    {r.format === 'xlsx' ? (
                      <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
                    ) : (
                      <FileText className="h-4 w-4 text-emerald-600" />
                    )}
                  </div>
                  <div>
                    <div className="text-sm font-medium text-slate-900 dark:text-white">{r.title}</div>
                    <div className="text-xs text-slate-500">
                      {r.format.toUpperCase()} · {formatShortDate(r.date_from)} to {formatShortDate(r.date_to)}
                      {r.summary_json && (
                        <> · Net Savings: <strong>{formatCurrency(r.summary_json.net_savings, r.summary_json.currency || currency)}</strong></>
                      )}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button onClick={() => handleDownload(r)} className="btn-secondary text-xs py-1.5 px-3">
                    <Download className="h-3.5 w-3.5" /> Download
                  </button>
                  <button onClick={() => handleDelete(r.id)} className="p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-slate-100 dark:hover:bg-slate-800">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
