import React, { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  TrendingUp,
  TrendingDown,
  Wallet,
  Target,
  Repeat,
  Landmark,
  Bot,
  BarChart3,
  ScanLine,
  HeartPulse,
  FileBarChart2,
  Bell,
  Settings,
  LogOut,
  Menu,
  X,
  Sun,
  Moon,
  ChevronLeft,
  ChevronRight,
  ShieldCheck,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useTheme } from '../../context/AppContext';
import api from '../../api/client';

const NAV_GROUPS = [
  {
    label: 'Overview',
    items: [
      { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
      { to: '/health-score', label: 'Health Score', icon: HeartPulse },
    ],
  },
  {
    label: 'Transactions',
    items: [
      { to: '/income', label: 'Income', icon: TrendingUp },
      { to: '/expenses', label: 'Expenses', icon: TrendingDown },
      { to: '/receipts', label: 'Receipt Scanner', icon: ScanLine },
    ],
  },
  {
    label: 'Planning',
    items: [
      { to: '/budgets', label: 'Budgets', icon: Wallet },
      { to: '/savings', label: 'Savings Goals', icon: Target },
      { to: '/subscriptions', label: 'Subscriptions', icon: Repeat },
      { to: '/loans', label: 'Debt & Loans', icon: Landmark },
    ],
  },
  {
    label: 'Intelligence',
    items: [
      { to: '/assistant', label: 'AI Assistant', icon: Bot },
      { to: '/analytics', label: 'ML Analytics', icon: BarChart3 },
      { to: '/reports', label: 'Reports', icon: FileBarChart2 },
    ],
  },
];

export function AppLayout() {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    let active = true;
    const fetchUnread = async () => {
      try {
        const { data } = await api.get('/notifications');
        if (active) setUnreadCount(data.unread_count || 0);
      } catch {
        // ignore
      }
    };
    fetchUnread();
    const id = setInterval(fetchUnread, 60000);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, [location.pathname]);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const renderNav = (isMobile = false) => (
    <div className="flex flex-col h-full">
      {/* Brand */}
      <div className="h-16 px-4 flex items-center justify-between border-b border-slate-200/70 dark:border-[#242e3b]">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="h-8 w-8 rounded-lg bg-emerald-600 flex items-center justify-center shrink-0 shadow-sm">
            <ShieldCheck className="h-4 w-4 text-white" />
          </div>
          {(!collapsed || isMobile) && (
            <div className="truncate">
              <div className="text-sm font-bold tracking-tight text-slate-900 dark:text-white leading-none">
                MANAGE MONEY
              </div>
              <div className="text-[10px] font-medium text-emerald-600 dark:text-emerald-400 mt-0.5 uppercase tracking-wider">
                Personal Finance AI
              </div>
            </div>
          )}
        </div>
        {isMobile ? (
          <button onClick={() => setMobileOpen(false)} className="p-1.5 rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800">
            <X className="h-4 w-4" />
          </button>
        ) : (
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="hidden lg:flex p-1 rounded-md text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-600"
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        )}
      </div>

      {/* Links */}
      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            {(!collapsed || isMobile) && (
              <div className="px-2.5 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                {group.label}
              </div>
            )}
            <div className="space-y-0.5">
              {group.items.map(({ to, label, icon: Icon, end }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={end}
                  title={collapsed && !isMobile ? label : undefined}
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-400'
                        : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-[#1e2631] hover:text-slate-900 dark:hover:text-slate-100'
                    } ${collapsed && !isMobile ? 'justify-center' : ''}`
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  {(!collapsed || isMobile) && <span className="truncate">{label}</span>}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>

      {/* Bottom */}
      <div className="p-3 border-t border-slate-200/70 dark:border-[#242e3b] space-y-1">
        <NavLink
          to="/notifications"
          className={({ isActive }) =>
            `flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-sm font-medium transition-colors ${
              isActive
                ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-400'
                : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-[#1e2631]'
            } ${collapsed && !isMobile ? 'justify-center' : ''}`
          }
        >
          <Bell className="h-4 w-4 shrink-0" />
          {(!collapsed || isMobile) && (
            <span className="flex-1 flex items-center justify-between">
              Notifications
              {unreadCount > 0 && (
                <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded-full bg-emerald-600 text-white">
                  {unreadCount}
                </span>
              )}
            </span>
          )}
        </NavLink>
        <NavLink
          to="/settings"
          className={({ isActive }) =>
            `flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-sm font-medium transition-colors ${
              isActive
                ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-400'
                : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-[#1e2631]'
            } ${collapsed && !isMobile ? 'justify-center' : ''}`
          }
        >
          <Settings className="h-4 w-4 shrink-0" />
          {(!collapsed || isMobile) && <span>Settings</span>}
        </NavLink>
        <button
          onClick={handleLogout}
          className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-sm font-medium text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-500/10 transition-colors ${
            collapsed && !isMobile ? 'justify-center' : ''
          }`}
        >
          <LogOut className="h-4 w-4 shrink-0" />
          {(!collapsed || isMobile) && <span>Sign out</span>}
        </button>
      </div>
    </div>
  );

  const initials = (user?.full_name || 'U')
    .split(' ')
    .map((p) => p[0])
    .join('')
    .toUpperCase()
    .slice(0, 2);

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-[#0f1318]">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden lg:flex flex-col fixed inset-y-0 left-0 z-30 bg-white dark:bg-[#141920] border-r border-slate-200/80 dark:border-[#242e3b] transition-all duration-200 ${
          collapsed ? 'w-[70px]' : 'w-60'
        }`}
      >
        {renderNav(false)}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 bg-white dark:bg-[#141920] shadow-xl h-full">
            {renderNav(true)}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className={`flex-1 flex flex-col min-w-0 transition-all duration-200 ${collapsed ? 'lg:pl-[70px]' : 'lg:pl-60'}`}>
        <header className="sticky top-0 z-20 h-16 bg-white/90 dark:bg-[#141920]/90 backdrop-blur border-b border-slate-200/80 dark:border-[#242e3b] px-4 sm:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden sm:block text-xs text-slate-500 dark:text-slate-400">
              Currency: <span className="font-semibold text-slate-800 dark:text-slate-200">{user?.currency || 'USD'}</span>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <button
              onClick={toggleTheme}
              className="p-2 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              aria-label="Toggle theme"
              title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <NavLink
              to="/notifications"
              className="relative p-2 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-emerald-500 ring-2 ring-white dark:ring-[#141920]" />
              )}
            </NavLink>
            <NavLink
              to="/settings"
              className="flex items-center gap-2.5 pl-2 pr-1 py-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              {user?.avatar_url ? (
                <img
                  src={user.avatar_url}
                  alt={user.full_name}
                  className="h-8 w-8 rounded-full object-cover border border-slate-200 dark:border-slate-700"
                />
              ) : (
                <div className="h-8 w-8 rounded-full bg-emerald-600 text-white text-xs font-semibold flex items-center justify-center">
                  {initials}
                </div>
              )}
              <div className="hidden md:block text-left pr-1">
                <div className="text-xs font-semibold text-slate-800 dark:text-slate-100 leading-tight max-w-[130px] truncate">
                  {user?.full_name}
                </div>
                <div className="text-[11px] text-slate-500 dark:text-slate-400 leading-tight max-w-[130px] truncate">
                  {user?.email}
                </div>
              </div>
            </NavLink>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-[1440px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
