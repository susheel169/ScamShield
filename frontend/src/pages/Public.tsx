import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronRight,
  Eye,
  EyeOff,
  Fingerprint,
  Layers3,
  LockKeyhole,
  ScanLine,
  Shield,
  ShieldCheck,
} from 'lucide-react'
import { Brand, Eyebrow, Notice } from '../components/UI'
import { PublicNav } from '../components/Layout'
import { Emblem } from '../components/Emblem'
import { capabilities, symbols, type User } from '../data'
import { useSession } from '../session'
import { messageOf, write } from '../api'

export function Landing() {
  const { user } = useSession()
  return (
    <>
      <PublicNav />
      <main id="content" className="landing wrap" tabIndex={-1}>
        <section className="hero">
          <div className="hero-copy">
            <Eyebrow>
              <span className="signal" />
              Digital fraud intelligence
            </Eyebrow>
            <h1>
              Pause before
              <br />
              <em>you trust.</em>
            </h1>
            <p>
              One private workspace for checking suspicious links, messages, and payment requests.
            </p>
            <div className="cta-row">
              <Link to={user ? '/dashboard' : '/register'} className="button cyan">
                {user ? 'Open dashboard' : 'Create workspace'}
                <ArrowRight size={18} />
              </Link>
              <Link to="/safety" className="subtle-link">
                Read the safety guide <ArrowUpRight size={16} />
              </Link>
            </div>
          </div>
          <figure className="hero-figure">
            <Emblem />
            <figcaption>
              <span>ScamShield</span>
              <span>Detect. Protect. Prevent.</span>
            </figcaption>
          </figure>
        </section>
        <div className="principles">
          <span>
            <Fingerprint />
            Private by default
          </span>
          <span>
            <ScanLine />
            Seven scan modules
          </span>
          <span>
            <BookOpen />
            Safety guidance available
          </span>
        </div>
        <section className="landing-section" id="capabilities">
          <div className="section-heading">
            <div>
              <Eyebrow>Platform capabilities</Eyebrow>
              <h2>Inside the workspace</h2>
            </div>
            <Link to="/scan" className="more">
              Explore scan center <ArrowRight size={15} />
            </Link>
          </div>
          <div className="feature-grid">
            {[
              {
                icon: Fingerprint,
                title: 'Your workspace',
                desc: 'Manage your profile, appearance, and scan history retention.',
                to: '/dashboard',
                status: 'Available',
              },
              {
                icon: Layers3,
                title: 'Scan modules',
                desc: 'Inspect a URL, message, image or payment request and review its evidence.',
                to: '/scan',
                status: 'Available',
              },
              {
                icon: ShieldCheck,
                title: 'Safety center',
                desc: 'Learn how to pause a suspicious payment and verify an unexpected request.',
                to: '/safety',
                status: 'Available',
              },
            ].map(({ icon: Icon, title, desc, to, status }) => (
              <Link to={to} key={title} className="feature">
                <span className="feature-top">
                  <Icon size={23} />
                  <span className="phase">{status}</span>
                </span>
                <h3>
                  {title}
                  <ArrowUpRight size={17} />
                </h3>
                <p>{desc}</p>
              </Link>
            ))}
          </div>
          <div className="catalogue-strip">
            {capabilities.map((c) => {
              const Icon = symbols[c.id]
              return (
                <span key={c.id}>
                  <Icon size={14} />
                  {c.short}
                </span>
              )
            })}
          </div>
        </section>
      </main>
      <footer className="public-footer wrap">
        <Brand />
        <span>Detect. Protect. Prevent.</span>
      </footer>
    </>
  )
}

export function PasswordField({
  label,
  id,
  value,
  onChange,
  autoComplete,
  min = 1,
}: {
  label: string
  id: string
  value: string
  onChange: (v: string) => void
  autoComplete: string
  min?: number
}) {
  const [visible, setVisible] = useState(false)
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="password-wrap">
        <input
          id={id}
          name={id}
          type={visible ? 'text' : 'password'}
          autoComplete={autoComplete}
          required
          minLength={min}
          maxLength={128}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
        <button
          type="button"
          aria-label={(visible ? 'Hide ' : 'Show ') + label.toLowerCase()}
          className="icon-button"
          onClick={() => setVisible(!visible)}
        >
          {visible ? <EyeOff size={17} /> : <Eye size={17} />}
        </button>
      </div>
    </div>
  )
}
export function AuthPage({ register = false }: { register?: boolean }) {
  const [name, setName] = useState(''),
    [email, setEmail] = useState(''),
    [password, setPassword] = useState('')
  const [error, setError] = useState(''),
    [sending, setSending] = useState(false)
  const { user, setUser } = useSession(),
    navigate = useNavigate(),
    loc = useLocation()
  const next =
    typeof loc.state?.next === 'string' &&
    /^\/(dashboard|scan|history|intelligence|community|safety|profile|settings|admin)(\/|\?|$)/.test(
      loc.state.next,
    )
      ? loc.state.next
      : '/dashboard'
  async function submit(e: FormEvent) {
    e.preventDefault()
    setError('')
    setSending(true)
    try {
      const u = await write<User>(
        '/auth/' + (register ? 'register' : 'login'),
        'POST',
        register ? { display_name: name, email, password } : { email, password },
      )
      setPassword('')
      setUser(u)
      navigate(next, { replace: true })
    } catch (err) {
      setError(messageOf(err))
    } finally {
      setSending(false)
    }
  }
  if (user) return <Navigate to={next} replace />
  return (
    <>
      <PublicNav />
      <main id="content" tabIndex={-1} className="auth-layout wrap">
        <aside className="auth-art">
          <Eyebrow>ScamShield workspace</Eyebrow>
          <h2>
            Detect.
            <br />
            Protect.
            <br />
            <em>Prevent.</em>
          </h2>
          <div className="auth-rule" />
          <p>
            <Shield size={18} /> Digital fraud intelligence &amp; prevention
          </p>
        </aside>
        <section className="auth-panel">
          <div className="tile-icon">
            <LockKeyhole size={22} />
          </div>
          <h1>{register ? 'Create your workspace' : 'Welcome back'}</h1>
          <p>
            {register
              ? 'Set up a personal account to explore ScamShield.'
              : 'Sign in to your ScamShield workspace.'}
          </p>
          {loc.state?.changed && (
            <Notice kind="success">Password changed. Sign in with your new password.</Notice>
          )}
          <form onSubmit={submit}>
            {register && (
              <label>
                Display name
                <input
                  required
                  maxLength={60}
                  autoComplete="nickname"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
            )}
            <label>
              Email address
              <input
                required
                type="email"
                maxLength={254}
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </label>
            <PasswordField
              label="Password"
              id="password"
              value={password}
              onChange={setPassword}
              min={register ? 12 : 1}
              autoComplete={register ? 'new-password' : 'current-password'}
            />
            {register && (
              <small className="hint">
                <Check size={13} /> Use 12–128 characters.
              </small>
            )}
            {error && <Notice kind="error">{error}</Notice>}
            <button className="button cyan wide" disabled={sending}>
              {sending ? 'Please wait…' : register ? 'Create account' : 'Sign in'}
              <ArrowRight size={16} />
            </button>
          </form>
          <div className="auth-switch">
            {register ? 'Already have an account?' : 'New to ScamShield?'}{' '}
            <Link to={register ? '/login' : '/register'} state={{ next }}>
              {register ? 'Sign in' : 'Create an account'}
            </Link>
          </div>
        </section>
      </main>
    </>
  )
}
export function StatusPage({ forbidden = false }: { forbidden?: boolean }) {
  return (
    <>
      <PublicNav />
      <main id="content" tabIndex={-1} className="status-page wrap">
        <Eyebrow>{forbidden ? '403 / Access restricted' : '404 / Page unavailable'}</Eyebrow>
        <h1>{forbidden ? 'Administrator access required' : 'Page not found'}</h1>
        <p>
          {forbidden
            ? 'This workspace is available to administrator accounts.'
            : 'The address may have changed. You can return to your workspace.'}
        </p>
        <Link to="/dashboard" className="button cyan">
          Go to dashboard <ChevronRight size={16} />
        </Link>
      </main>
    </>
  )
}
