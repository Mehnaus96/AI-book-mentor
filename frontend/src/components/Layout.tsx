import { useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  BarChart3,
  BookOpen,
  Compass,
  FileText,
  GraduationCap,
  LayoutDashboard,
  Library,
  LogOut,
  Menu,
  MessageSquareText,
  Network,
  Settings,
  ShieldAlert,
  X,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'

export const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/library', label: 'My Library', icon: Library },
  { to: '/assistant', label: 'AI Book Assistant', icon: MessageSquareText },
  { to: '/teach', label: 'Teach Me', icon: GraduationCap },
  { to: '/summaries', label: 'Summaries', icon: FileText },
  { to: '/recommendations', label: 'Recommendations', icon: Compass },
  { to: '/knowledge', label: 'Knowledge Explorer', icon: Network },
  { to: '/analytics', label: 'Learning Analytics', icon: BarChart3 },
  { to: '/security-lab', label: 'AI Security Lab', icon: ShieldAlert },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export function Layout() {
  const { user, logout } = useAuth()
  const [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()

  const activeItem = NAV_ITEMS.find((n) => (n.end ? location.pathname === n.to : location.pathname.startsWith(n.to)))

  const sidebarContent = (
    <div className="flex flex-col h-full bg-[#F5F1E9] border-r border-[#E6DFD3]">
      <div className="px-5 pt-6 pb-5 flex items-center justify-between border-b border-[#E6DFD3]">
        <div className="flex items-center gap-2.5">
          <div className="h-8 w-8 rounded-lg bg-[#172033] flex items-center justify-center shrink-0">
            <BookOpen className="h-4 w-4 text-[#E3A85E]" />
          </div>
          <div>
            <div className="font-editorial text-[17px] leading-tight text-[#172033] font-medium">
              BookMentor AI
            </div>
            <div className="text-[10.5px] text-[#7A7163] tracking-wide">Deep Reading OS</div>
          </div>
        </div>
        <button onClick={() => setMobileOpen(false)} className="lg:hidden p-1 text-[#5A6478]">
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-0.5">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-[13.5px] font-medium transition-colors ${
                isActive
                  ? 'bg-[#FFFFFF] text-[#172033] border border-[#E6DFD3] shadow-[0_1px_2px_rgba(23,32,51,0.04)]'
                  : 'text-[#556074] hover:bg-[#ECE6DA] hover:text-[#172033] border border-transparent'
              }`
            }
          >
            {({ isActive }) => (
              <>
                <Icon className={`h-4 w-4 shrink-0 ${isActive ? 'text-[#B46B1B]' : 'text-[#7A8294]'}`} />
                <span className="truncate">{label}</span>
              </>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="p-3.5 border-t border-[#E6DFD3]">
        <div className="flex items-center gap-2.5 px-2 py-2 rounded-lg">
          <div className="h-8 w-8 rounded-full bg-[#172033] text-[#FAF8F4] flex items-center justify-center text-xs font-semibold shrink-0">
            {(user?.full_name || 'R').slice(0, 1).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-medium text-[#172033] truncate">{user?.full_name}</div>
            <div className="text-[11px] text-[#7A8294] truncate">{user?.email}</div>
          </div>
          <button
            onClick={logout}
            title="Sign out"
            className="p-1.5 rounded-md text-[#7A8294] hover:text-[#172033] hover:bg-[#E7E0D3] transition"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen flex bg-[#FAF8F4]">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-[248px] shrink-0 sticky top-0 h-screen">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-[#172033]/35" onClick={() => setMobileOpen(false)} />
          <div className="relative w-[260px] h-full z-10">{sidebarContent}</div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="lg:hidden sticky top-0 z-30 flex items-center justify-between px-4 py-3 bg-[#FAF8F4]/95 backdrop-blur border-b border-[#E6DFD3]">
          <button onClick={() => setMobileOpen(true)} className="p-1.5 rounded-md text-[#172033] hover:bg-[#EFEAE0]">
            <Menu className="h-5 w-5" />
          </button>
          <span className="font-editorial text-lg text-[#172033]">{activeItem?.label || 'BookMentor AI'}</span>
          <div className="w-8" />
        </header>

        <main className="flex-1 px-5 py-6 lg:px-10 lg:py-8 max-w-[1360px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
