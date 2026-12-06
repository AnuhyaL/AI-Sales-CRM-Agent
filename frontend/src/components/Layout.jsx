import { useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  BarChart3, Bot, BookOpen, CalendarClock, LayoutDashboard, LogOut, Mail, Menu, Settings, Sparkles, Users, X,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { initials } from '../lib/format'

const NAV = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/leads', label: 'Lead Management', icon: Users },
  { to: '/qualification', label: 'AI Qualification', icon: Sparkles },
  { to: '/assistant', label: 'AI Sales Assistant', icon: Bot },
  { to: '/follow-ups', label: 'Follow-ups', icon: CalendarClock },
  { to: '/emails', label: 'Email Automation', icon: Mail },
  { to: '/knowledge', label: 'Knowledge Base', icon: BookOpen },
  { to: '/analytics', label: 'Analytics & Reports', icon: BarChart3 },
  { to: '/settings', label: 'Settings', icon: Settings },
]

function Sidebar({ onNavigate }) {
  const { user, logout } = useAuth()
  return (
    <div className="flex h-full flex-col bg-forest-900 text-forest-100">
      <div className="flex items-center gap-3 px-5 py-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/15 ring-1 ring-emerald-400/30">
          <Sparkles size={18} className="text-emerald-300" />
        </div>
        <div>
          <p className="text-sm font-semibold text-white">AI Sales &amp; CRM</p>
          <p className="text-[11px] text-forest-300">Intelligent lead agent</p>
        </div>
      </div>
      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-2">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} onClick={onNavigate}
            className={({ isActive }) => `group flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition ${isActive
              ? 'bg-emerald-500/15 font-medium text-white ring-1 ring-emerald-400/20'
              : 'text-forest-200 hover:bg-white/5 hover:text-white'}`}>
            {({ isActive }) => (<>
              <Icon size={18} className={isActive ? 'text-emerald-300' : 'text-forest-300 group-hover:text-emerald-200'} />
              {label}
            </>)}
          </NavLink>
        ))}
      </nav>
      <div className="m-3 rounded-xl bg-white/5 p-3">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-full bg-emerald-500 text-sm font-semibold text-forest-950">
            {initials(user?.full_name)}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-white">{user?.full_name}</p>
            <p className="text-xs capitalize text-forest-300">{user?.role}</p>
          </div>
          <button onClick={logout} className="rounded-lg p-1.5 text-forest-300 hover:bg-white/10 hover:text-white" title="Sign out" aria-label="Sign out">
            <LogOut size={16} />
          </button>
        </div>
      </div>
    </div>
  )
}

export default function Layout() {
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const current = NAV.find((n) => (n.end ? location.pathname === n.to : location.pathname.startsWith(n.to)))
  return (
    <div className="min-h-screen lg:pl-64">
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 lg:block"><Sidebar /></aside>
      {open && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-forest-950/50" onClick={() => setOpen(false)} />
          <aside className="fade-in absolute inset-y-0 left-0 w-72"><Sidebar onNavigate={() => setOpen(false)} /></aside>
          <button className="absolute right-4 top-4 rounded-lg bg-white/10 p-2 text-white" onClick={() => setOpen(false)} aria-label="Close menu"><X size={18} /></button>
        </div>
      )}
      <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-slate-200/70 bg-white/80 px-4 py-3 backdrop-blur lg:hidden">
        <button className="btn-ghost p-2" onClick={() => setOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
        <span className="font-semibold text-forest-900">{current?.label || 'AI Sales & CRM'}</span>
      </header>
      <main className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <Outlet />
      </main>
    </div>
  )
}
