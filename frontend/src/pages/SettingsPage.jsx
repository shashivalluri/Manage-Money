import React, { useEffect, useState } from 'react';
import { Camera, Download, Shield, Trash2, KeyRound, Laptop } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useTheme, useToast } from '../context/AppContext';
import { formatShortDate } from '../utils/format';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { useNavigate } from 'react-router-dom';

export function SettingsPage() {
  const { user, setUser, logout } = useAuth();
  const { theme, setTheme } = useTheme();
  const { toast } = useToast();
  const navigate = useNavigate();

  const [profileForm, setProfileForm] = useState({
    full_name: user?.full_name || '',
    currency: user?.currency || 'USD',
    monthly_income_target: user?.monthly_income_target || 0,
    occupation: user?.profile?.occupation || '',
    phone: user?.profile?.phone || '',
    bio: user?.profile?.bio || '',
    emergency_fund_months: user?.profile?.emergency_fund_months || 6,
  });
  const [prefs, setPrefs] = useState(
    user?.profile?.notification_prefs || {
      budget_alerts: true,
      bill_reminders: true,
      goal_reminders: true,
      subscription_reminders: true,
      anomaly_alerts: true,
    }
  );
  const [pwForm, setPwForm] = useState({ current_password: '', new_password: '' });
  const [sessions, setSessions] = useState([]);
  const [deleteOpen, setDeleteOpen] = useState(false);

  useEffect(() => {
    api.get('/auth/sessions').then(({ data }) => setSessions(data)).catch(() => {});
  }, []);

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    try {
      const { data } = await api.put('/users/me', {
        ...profileForm,
        monthly_income_target: Number(profileForm.monthly_income_target || 0),
        emergency_fund_months: Number(profileForm.emergency_fund_months || 6),
        theme,
        notification_prefs: prefs,
      });
      setUser(data);
      toast('Profile & preferences saved.');
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleAvatar = async (file) => {
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      const { data } = await api.post('/users/me/avatar', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setUser(data);
      toast('Profile photo updated.');
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    try {
      await api.post('/auth/change-password', pwForm);
      setPwForm({ current_password: '', new_password: '' });
      toast('Password updated.');
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const revokeSession = async (id) => {
    await api.delete(`/auth/sessions/${id}`);
    setSessions((s) => s.map((x) => (x.id === id ? { ...x, revoked: true } : x)));
    toast('Session revoked.');
  };

  const handleExport = async () => {
    const res = await api.get('/users/me/export', { responseType: 'blob' });
    const url = window.URL.createObjectURL(new Blob([res.data]));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'manage_money_export.json';
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
    toast('Personal data exported.');
  };

  const handleDeleteAccount = async () => {
    await api.delete('/users/me');
    await logout();
    toast('Your account and all financial data were deleted.');
    navigate('/register');
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-xl font-semibold text-slate-900 dark:text-white">Account & Security Settings</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Manage your profile, currency, alerts, active sessions, and data privacy
        </p>
      </div>

      {/* Profile */}
      <form onSubmit={handleSaveProfile} className="card p-6 space-y-5">
        <div className="flex items-center gap-4">
          <div className="relative">
            {user?.avatar_url ? (
              <img src={user.avatar_url} alt={user.full_name} className="h-16 w-16 rounded-full object-cover border border-slate-200 dark:border-slate-700" />
            ) : (
              <div className="h-16 w-16 rounded-full bg-emerald-600 text-white text-xl font-semibold flex items-center justify-center">
                {(user?.full_name || 'U')[0].toUpperCase()}
              </div>
            )}
            <label className="absolute -bottom-1 -right-1 h-7 w-7 rounded-full bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 flex items-center justify-center cursor-pointer shadow-sm hover:bg-slate-50">
              <Camera className="h-3.5 w-3.5 text-slate-600 dark:text-slate-300" />
              <input type="file" className="hidden" accept="image/jpeg,image/png,image/webp" onChange={(e) => handleAvatar(e.target.files?.[0])} />
            </label>
          </div>
          <div>
            <div className="text-sm font-semibold text-slate-900 dark:text-white">{user?.full_name}</div>
            <div className="text-xs text-slate-500">{user?.email}</div>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="label">Full name</label>
            <input className="input" value={profileForm.full_name} onChange={(e) => setProfileForm({ ...profileForm, full_name: e.target.value })} required />
          </div>
          <div>
            <label className="label">Currency</label>
            <select className="input" value={profileForm.currency} onChange={(e) => setProfileForm({ ...profileForm, currency: e.target.value })}>
              <option value="USD">USD — US Dollar</option>
              <option value="INR">INR — Indian Rupee</option>
              <option value="EUR">EUR — Euro</option>
              <option value="GBP">GBP — British Pound</option>
              <option value="CAD">CAD — Canadian Dollar</option>
              <option value="AUD">AUD — Australian Dollar</option>
            </select>
          </div>
          <div>
            <label className="label">Occupation</label>
            <input className="input" value={profileForm.occupation} onChange={(e) => setProfileForm({ ...profileForm, occupation: e.target.value })} />
          </div>
          <div>
            <label className="label">Emergency fund target (months)</label>
            <input type="number" min="1" max="36" className="input" value={profileForm.emergency_fund_months} onChange={(e) => setProfileForm({ ...profileForm, emergency_fund_months: e.target.value })} />
          </div>
        </div>

        <div>
          <label className="label">Theme preference</label>
          <div className="flex gap-2">
            {['light', 'dark'].map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setTheme(t)}
                className={theme === t ? 'btn-primary text-xs capitalize' : 'btn-secondary text-xs capitalize'}
              >
                {t} mode
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="label">Notification Preferences</label>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
            {Object.entries(prefs).map(([k, v]) => (
              <label key={k} className="flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={Boolean(v)}
                  onChange={(e) => setPrefs({ ...prefs, [k]: e.target.checked })}
                  className="rounded border-slate-300 text-emerald-600 focus:ring-emerald-500"
                />
                <span className="capitalize">{k.replace(/_/g, ' ')}</span>
              </label>
            ))}
          </div>
        </div>

        <div className="flex justify-end">
          <button type="submit" className="btn-primary">Save Changes</button>
        </div>
      </form>

      {/* Change Password */}
      <form onSubmit={handleChangePassword} className="card p-6 space-y-4">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-emerald-600" /> Change Password
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="label">Current password</label>
            <input type="password" className="input" value={pwForm.current_password} onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })} required />
          </div>
          <div>
            <label className="label">New password (min 8 chars)</label>
            <input type="password" className="input" minLength={8} value={pwForm.new_password} onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })} required />
          </div>
        </div>
        <div className="flex justify-end">
          <button type="submit" className="btn-secondary">Update Password</button>
        </div>
      </form>

      {/* Sessions */}
      <div className="card p-6 space-y-3">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
          <Laptop className="h-4 w-4 text-emerald-600" /> Active Sessions
        </h2>
        <div className="divide-y divide-slate-100 dark:divide-[#242e3b]">
          {sessions.slice(0, 6).map((s) => (
            <div key={s.id} className="py-2.5 flex items-center justify-between text-xs gap-2">
              <div className="min-w-0">
                <div className="font-medium text-slate-800 dark:text-slate-200 truncate">{s.device_info || 'Browser session'}</div>
                <div className="text-slate-500">{s.ip_address || 'IP unknown'} · {formatShortDate(s.created_at)}</div>
              </div>
              {s.revoked ? (
                <span className="text-slate-400">Revoked</span>
              ) : (
                <button onClick={() => revokeSession(s.id)} className="btn-secondary py-1 px-2.5 text-xs">Revoke</button>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Privacy & Data Control */}
      <div className="card p-6 space-y-4 border-rose-200/60 dark:border-rose-500/20">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
          <Shield className="h-4 w-4 text-emerald-600" /> Data Export & Privacy
        </h2>
        <div className="flex flex-wrap gap-3">
          <button onClick={handleExport} className="btn-secondary text-xs">
            <Download className="h-3.5 w-3.5" /> Export All My Data (JSON)
          </button>
          <button onClick={() => setDeleteOpen(true)} className="btn-danger text-xs">
            <Trash2 className="h-3.5 w-3.5" /> Delete Account & Data
          </button>
        </div>
      </div>

      <ConfirmDialog
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        onConfirm={handleDeleteAccount}
        title="Permanently delete account"
        message="This will permanently delete your profile, transactions, budgets, goals, receipts, and reports. This action cannot be undone."
        confirmLabel="Delete Forever"
      />
    </div>
  );
}
