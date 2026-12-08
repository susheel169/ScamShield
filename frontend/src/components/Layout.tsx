import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  BookOpen,
  ChevronRight,
  CircleUserRound,
  Fingerprint,
  History,
  LayoutGrid,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Radar,
  ScanLine,
  Settings2,
  Shield,
  UsersRound,
  X,
} from 'lucide-react'
import { Brand, Failure, Loading } from './UI'
import { useSession, useUser } from '../session'
import { messageOf, write } from '../api'

export function PublicNav() {
  const { user } = useSession()
  return (
    <header className="public-nav wrap">
      <Brand />
      <nav aria-label="Public navigation">
        <Link className="public-link" to="/#capabilities">
          Capabilities
        </Link>
        <Link className="public-link" to="/safety">
          Safety center
        </Link>
        {user ? (
          <Link className="button small cyan" to="/dashboard">
            Open dashboard <ChevronRight size={15} />
          </Link>
        ) : (
          <Link className="button small outline" to="/login">
            Sign in <ChevronRight size={15} />
          </Link>
        )}
      </nav>
    </header>
  )
}
const mainNav = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutGrid },
  { to: '/scan', label: 'Scan center', icon: ScanLine },
  { to: '/history', label: 'Scan history', icon: History },
  { to: '/intelligence', label: 'Threat intelligence', icon: Radar },
  { to: '/community', label: 'Community reports', icon: UsersRound },
  { to: '/safety', label: 'Safety center', icon: BookOpen },
]
const accountNav = [
  { to: '/profile', label: 'User profile', icon: CircleUserRound },
  { to: '/settings', label: 'Settings', icon: Settings2 },
]
export function RequireAuth() {
  const { user, busy, error, reload } = useSession()
  const loc = useLocation()
  if (busy || error)
    return (
      <main className="center-stage">
        <Brand />
        {busy ? <Loading /> : <Failure message={error} retry={reload} />}
      </main>
    )
  return user ? (
    <Outlet />
  ) : (
    <Navigate to="/login" state={{ next: loc.pathname + loc.search }} replace />
  )
}
function Navigation({ close }: { close?: () => void }) {
  const u = useUser()
  const sections = [
    { title: 'Workspace', links: mainNav },
    { title: 'Account', links: accountNav },
  ]
  if (u.role === 'admin')
    sections.push({
      title: 'Administration',
      links: [{ to: '/admin', label: 'Admin workspace', icon: Shield }],
    })
  return (
    <>
      <Brand to="/dashboard" />
      <nav className="side-nav" aria-label="Workspace navigation">
        {sections.map((section) => (
          <div key={section.title}>
            <div className="nav-label">{section.title}</div>
            {section.links.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                aria-label={label}
                title={label}
                onClick={close}
                className={({ isActive }) => 'nav-item' + (isActive ? ' active' : '')}
              >
                <Icon size={17} />
                <span className="nav-text">{label}</span>
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
    </>
  )
}
export function Shell({ children }: { children?: React.ReactNode }) {
  const u = useUser(),
    session = useSession(),
    loc = useLocation(),
    navigate = useNavigate()
  const dialog = useRef<HTMLDialogElement>(null)
  const [collapsed, setCollapsed] = useState(false)
  const [error, setError] = useState(''),
    [leaving, setLeaving] = useState(false)
  useEffect(() => {
    dialog.current?.close()
  }, [loc.pathname])
  async function logout() {
    setLeaving(true)
    try {
      await write('/auth/logout')
      session.setUser(null)
      navigate('/login', { replace: true })
    } catch (e) {
      setError(messageOf(e))
    } finally {
      setLeaving(false)
    }
  }
  const label =
    [...mainNav, ...accountNav].find(
      (v) => loc.pathname === v.to || loc.pathname.startsWith(v.to + '/'),
    )?.label ?? 'Admin workspace'
  const account = (
    <div className="side-bottom">
      <div className="side-person">
        <span className="avatar">{u.display_name.slice(0, 1).toUpperCase()}</span>
        <div>
          <strong>{u.display_name}</strong>
          <small>{u.role === 'admin' ? 'Administrator' : 'Personal workspace'}</small>
        </div>
      </div>
      <button disabled={leaving} className="logout" aria-label="Sign out" onClick={logout}>
        <LogOut size={15} /> Sign out
      </button>
    </div>
  )
  return (
    <div className={'workspace' + (collapsed ? ' sidebar-collapsed' : '')}>
      <aside className="sidebar">
        <Navigation />
        <button
          className="sidebar-toggle icon-button"
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!collapsed}
          onClick={() => setCollapsed((v) => !v)}
        >
          {collapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
          <span className="nav-text">Collapse sidebar</span>
        </button>
        {account}
      </aside>
      <dialog
        className="drawer"
        ref={dialog}
        aria-label="Navigation menu"
        onClick={(e) => {
          if (e.target === dialog.current) dialog.current.close()
        }}
      >
        <div className="drawer-body">
          <button
            className="icon-button drawer-close"
            aria-label="Close navigation"
            onClick={() => dialog.current?.close()}
          >
            <X />
          </button>
          <Navigation close={() => dialog.current?.close()} />
          {account}
        </div>
      </dialog>
      <div className="workarea">
        <header className="work-top">
          <button
            className="icon-button menu-toggle"
            aria-label="Open navigation"
            onClick={() => dialog.current?.showModal()}
          >
            <Menu />
          </button>
          <div className="bread">
            <Fingerprint size={17} />
            <span>Workspace</span>
            <ChevronRight size={13} />
            <strong>{label}</strong>
          </div>
          <Link
            to="/profile"
            className="top-account"
            aria-label={
              (u.role === 'admin' ? 'Administrator' : 'Personal account') + ', open user profile'
            }
          >
            <span className="role-dot" />
            {u.role === 'admin' ? 'Administrator' : 'Personal account'}
            <ChevronRight size={13} />
          </Link>
        </header>
        <main id="content" tabIndex={-1} className="work-content">
          {error && <Failure message={error} retry={logout} />}
          {children ?? <Outlet />}
        </main>
        <footer className="work-footer">Developed by Susheel Kumar</footer>
      </div>
    </div>
  )
}
