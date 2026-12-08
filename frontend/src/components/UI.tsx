import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, ArrowRight, LoaderCircle, ShieldCheck, type LucideIcon } from 'lucide-react'

export function Brand({ to = '/' }: { to?: string }) {
  return (
    <Link className="brand" to={to} aria-label="ScamShield home">
      <img src="/shield.svg" alt="" />
      <span>
        Scam<span className="word-end">Shield</span>
      </span>
    </Link>
  )
}
export function Eyebrow({ children }: { children: ReactNode }) {
  return <div className="eyebrow">{children}</div>
}
export function Intro({
  kicker,
  title,
  children,
}: {
  kicker: string
  title: string
  children?: ReactNode
}) {
  return (
    <header className="intro">
      <Eyebrow>{kicker}</Eyebrow>
      <h1>{title}</h1>
      {children && <p>{children}</p>}
    </header>
  )
}
export function Empty({
  icon: Icon = ShieldCheck,
  title,
  children,
}: {
  icon?: LucideIcon
  title: string
  children: ReactNode
}) {
  return (
    <div className="empty">
      <span className="empty-icon">
        <Icon size={25} />
      </span>
      <h3>{title}</h3>
      <p>{children}</p>
    </div>
  )
}
export function Notice({
  children,
  kind = 'info',
}: {
  children: ReactNode
  kind?: 'info' | 'error' | 'success'
}) {
  return (
    <div className={'notice ' + kind} role={kind === 'error' ? 'alert' : 'status'}>
      {children}
    </div>
  )
}
export function Loading({ children = 'Loading workspace…' }: { children?: ReactNode }) {
  return (
    <div className="loading" role="status">
      <LoaderCircle className="spin" size={18} />
      {children}
    </div>
  )
}
export function Failure({ message, retry }: { message: string; retry: () => void }) {
  return (
    <Notice kind="error">
      {message}{' '}
      <button className="text-button" onClick={retry}>
        Try again
      </button>
    </Notice>
  )
}
export function More({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link className="more" to={to}>
      {children}
      <ArrowRight size={15} />
    </Link>
  )
}
export function Pager({
  offset,
  total,
  size,
  onChange,
}: {
  offset: number
  total: number
  size: number
  onChange: (n: number) => void
}) {
  if (!total) return null
  return (
    <div className="pager">
      <span>
        {offset + 1}–{Math.min(offset + size, total)} of {total}
      </span>
      <button
        className="icon-button"
        aria-label="Previous page"
        disabled={!offset}
        onClick={() => onChange(Math.max(0, offset - size))}
      >
        <ArrowLeft size={16} />
      </button>
      <button
        className="icon-button"
        aria-label="Next page"
        disabled={offset + size >= total}
        onClick={() => onChange(offset + size)}
      >
        <ArrowRight size={16} />
      </button>
    </div>
  )
}
