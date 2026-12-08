import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Check,
  Fingerprint,
  KeyRound,
  Laptop,
  LockKeyhole,
  Moon,
  Sun,
  UserRound,
} from 'lucide-react'
import { Intro, Notice } from '../components/UI'
import { PasswordField } from './Public'
import { useSession, useUser } from '../session'
import { day, type Prefs, type Theme, type User } from '../data'
import { messageOf, write } from '../api'

export function ProfilePage() {
  const user = useUser(),
    { setUser } = useSession()
  const [name, setName] = useState(user.display_name),
    [busy, setBusy] = useState(false),
    [ok, setOk] = useState(''),
    [err, setErr] = useState('')
  async function save(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setErr('')
    setOk('')
    try {
      const result = await write<User>('/profile', 'PATCH', { display_name: name })
      setUser(result)
      setName(result.display_name)
      setOk('Profile saved.')
    } catch (e) {
      setErr(messageOf(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Intro kicker="Account / Identity" title="User profile">
        Manage how your name appears in the workspace.
      </Intro>
      <div className="settings-grid">
        <section className="panel">
          <div className="panel-heading">
            <h2>
              <UserRound size={19} />
              Profile details
            </h2>
          </div>
          <form onSubmit={save}>
            <label>
              Display name
              <input
                value={name}
                required
                maxLength={60}
                autoComplete="nickname"
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            {ok && <Notice kind="success">{ok}</Notice>}
            {err && <Notice kind="error">{err}</Notice>}
            <button className="button cyan" disabled={busy || name === user.display_name}>
              {busy ? 'Saving…' : 'Save profile'}
            </button>
          </form>
        </section>
        <section className="panel">
          <div className="panel-heading">
            <h2>
              <Fingerprint size={18} />
              Account information
            </h2>
          </div>
          <dl className="facts">
            <dt>Email address</dt>
            <dd>{user.email}</dd>
            <dt>Access level</dt>
            <dd>{user.role === 'admin' ? 'Administrator' : 'Standard user'}</dd>
            <dt>Member since</dt>
            <dd>{day(user.created_at)}</dd>
          </dl>
        </section>
      </div>
    </>
  )
}
const themes: { value: Theme; label: string; icon: typeof Moon }[] = [
  { value: 'dark', label: 'Dark', icon: Moon },
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'system', label: 'System', icon: Laptop },
]
export function SettingsPage() {
  const u = useUser(),
    { setUser } = useSession(),
    navigate = useNavigate()
  const [prefs, setPrefs] = useState<Prefs>(u.preferences),
    [current, setCurrent] = useState(''),
    [next, setNext] = useState('')
  const [busy, setBusy] = useState(''),
    [notice, setNotice] = useState(''),
    [error, setError] = useState(''),
    [pwError, setPwError] = useState('')
  async function save(e: FormEvent) {
    e.preventDefault()
    setBusy('prefs')
    setError('')
    setNotice('')
    try {
      setUser(await write<User>('/preferences', 'PUT', prefs))
      setNotice('Preferences saved.')
    } catch (e) {
      setError(messageOf(e))
    } finally {
      setBusy('')
    }
  }
  async function change(e: FormEvent) {
    e.preventDefault()
    setBusy('password')
    setPwError('')
    try {
      await write('/auth/password', 'POST', { current_password: current, new_password: next })
      setCurrent('')
      setNext('')
      setUser(null)
      navigate('/login', { replace: true, state: { changed: true } })
    } catch (e) {
      setPwError(messageOf(e))
    } finally {
      setBusy('')
    }
  }
  return (
    <>
      <Intro kicker="Account / Preferences" title="Settings">
        Choose your appearance, history window, and account password.
      </Intro>
      <div className="settings-grid">
        <section className="panel">
          <div className="panel-heading">
            <h2>
              <Laptop size={19} />
              Workspace preferences
            </h2>
          </div>
          <form onSubmit={save}>
            <fieldset>
              <legend>Appearance</legend>
              <div className="theme-list">
                {themes.map(({ value, label, icon: Icon }) => (
                  <label
                    key={value}
                    className={'theme-option ' + (prefs.theme === value ? 'checked' : '')}
                  >
                    <input
                      type="radio"
                      name="theme"
                      value={value}
                      checked={prefs.theme === value}
                      onChange={() => setPrefs({ ...prefs, theme: value })}
                    />
                    <Icon size={18} />
                    {label}
                  </label>
                ))}
              </div>
            </fieldset>
            <label>
              Scan history retention
              <select
                value={prefs.retention_days}
                onChange={(e) =>
                  setPrefs({
                    ...prefs,
                    retention_days: Number(e.target.value) as Prefs['retention_days'],
                  })
                }
              >
                <option value="0">Off — keep no history</option>
                {[7, 30, 90].map((n) => (
                  <option key={n} value={n}>
                    {n} days
                  </option>
                ))}
              </select>
            </label>
            <p className="hint">
              Saving a shorter window permanently deletes older scan records and their findings.
            </p>
            {notice && <Notice kind="success">{notice}</Notice>}
            {error && <Notice kind="error">{error}</Notice>}
            <button
              className="button cyan"
              disabled={
                !!busy ||
                (prefs.theme === u.preferences.theme &&
                  prefs.retention_days === u.preferences.retention_days)
              }
            >
              <Check size={16} />
              Save preferences
            </button>
          </form>
        </section>
        <section className="panel">
          <div className="panel-heading">
            <h2>
              <KeyRound size={19} />
              Change password
            </h2>
          </div>
          <form onSubmit={change}>
            <PasswordField
              id="current"
              label="Current password"
              value={current}
              onChange={setCurrent}
              autoComplete="current-password"
            />
            <PasswordField
              id="new"
              label="New password"
              min={12}
              value={next}
              onChange={setNext}
              autoComplete="new-password"
            />
            <p className="hint">
              Use 12–128 characters. Changing your password signs out every session, including this
              one.
            </p>
            {pwError && <Notice kind="error">{pwError}</Notice>}
            <button className="button outline" disabled={!!busy}>
              <LockKeyhole size={15} />
              Change password
            </button>
          </form>
        </section>
      </div>
    </>
  )
}
