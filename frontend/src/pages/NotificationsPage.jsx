import React, { useCallback, useEffect, useState } from 'react';
import { Bell, CheckCheck, RefreshCw, AlertTriangle, Info, CheckCircle2 } from 'lucide-react';
import api, { extractErrorMessage } from '../api/client';
import { useToast } from '../context/AppContext';
import { formatShortDate } from '../utils/format';
import { EmptyState } from '../components/ui/Common';

export function NotificationsPage() {
  const { toast } = useToast();
  const [items, setItems] = useState([]);
  const [unread, setUnread] = useState(0);

  const loadNotifs = useCallback(async () => {
    const { data } = await api.get('/notifications');
    setItems(data.items);
    setUnread(data.unread_count);
  }, []);

  useEffect(() => { loadNotifs(); }, [loadNotifs]);

  const markRead = async (id) => {
    await api.patch(`/notifications/${id}/read`);
    loadNotifs();
  };

  const markAllRead = async () => {
    await api.post('/notifications/read-all');
    toast('All notifications marked as read.');
    loadNotifs();
  };

  const checkAlerts = async () => {
    try {
      const { data } = await api.post('/notifications/check');
      toast(data.new_notifications > 0 ? `${data.new_notifications} new alert(s) found.` : 'All caught up — no new alerts.');
      loadNotifs();
    } catch (err) {
      toast(extractErrorMessage(err), 'error');
    }
  };

  const sevIcon = {
    danger: <AlertTriangle className="h-4 w-4 text-rose-500 shrink-0" />,
    warning: <AlertTriangle className="h-4 w-4 text-amber-500 shrink-0" />,
    success: <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0" />,
    info: <Info className="h-4 w-4 text-sky-500 shrink-0" />,
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-white">Notification Center</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Deduplicated budget threshold alerts, renewal reminders, goal deadlines, and anomaly flags ({unread} unread)
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={checkAlerts} className="btn-secondary text-xs">
            <RefreshCw className="h-3.5 w-3.5" /> Scan Alerts
          </button>
          {unread > 0 && (
            <button onClick={markAllRead} className="btn-primary text-xs">
              <CheckCheck className="h-3.5 w-3.5" /> Mark All Read
            </button>
          )}
        </div>
      </div>

      <div className="card overflow-hidden">
        {items.length === 0 ? (
          <EmptyState
            icon={Bell}
            title="No notifications"
            description="Budget alerts, upcoming bill reminders, and unusual transaction alerts will appear here."
          />
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-[#242e3b]">
            {items.map((n) => (
              <div
                key={n.id}
                onClick={() => !n.is_read && markRead(n.id)}
                className={`p-4 flex items-start gap-3 transition-colors ${
                  !n.is_read
                    ? 'bg-emerald-50/40 dark:bg-emerald-500/5 cursor-pointer hover:bg-emerald-50/70'
                    : 'opacity-75'
                }`}
              >
                <div className="mt-0.5">{sevIcon[n.severity] || sevIcon.info}</div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-sm font-medium text-slate-900 dark:text-white flex items-center gap-2">
                      {n.title}
                      {!n.is_read && <span className="h-2 w-2 rounded-full bg-emerald-500" />}
                    </div>
                    <span className="text-[11px] text-slate-400 shrink-0">{formatShortDate(n.created_at)}</span>
                  </div>
                  <p className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">{n.message}</p>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
