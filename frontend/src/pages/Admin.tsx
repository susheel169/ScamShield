import { ReportList } from './Community'
import { useState } from 'react'
import { Navigate } from 'react-router-dom'
import { Activity, ClipboardList, Database, ScrollText, Shield, UsersRound } from 'lucide-react'
import { Empty, Failure, Intro, Loading, Notice, Pager } from '../components/UI'
import { useUser } from '../session'
import { moment, type Page } from '../data'
import { messageOf, write } from '../api'
import { useResource } from '../useResource'

type Overview = {
  registered: number
  active: number
  disabled: number
  administrators: number
  database_ready: boolean
}
type Member = { id: string; email: string; name: string; active: boolean; role: string }
type Event = {
  id: string
  action: string
  actor_id: string | null
  target_id: string | null
  created_at: string
}
function AdminWorkspace() {
  const [tab, setTab] = useState<'accounts' | 'audit' | 'moderation'>('accounts'),
    [uOff, setUOff] = useState(0),
    [aOff, setAOff] = useState(0)
  const [pending, setPending] = useState<Member | null>(null),
    [busy, setBusy] = useState(false),
    [err, setErr] = useState(''),
    [msg, setMsg] = useState('')
  const [search, setSearch] = useState(''),
    [query, setQuery] = useState(''),
    [status, setStatus] = useState('all'),
    [order, setOrder] = useState('newest')
  const overview = useResource<Overview>('/admin/overview'),
    users = useResource<Page<Member>>(
      tab === 'accounts'
        ? '/admin/users?' +
            new URLSearchParams({ limit: '10', offset: String(uOff), q: query, status, order })
        : null,
    )
  const audit = useResource<Page<Event>>(
    tab === 'audit' ? '/admin/audit?limit=10&offset=' + aOff : null,
  )
  async function toggle() {
    if (!pending) return
    setBusy(true)
    setErr('')
    try {
      await write('/admin/users/' + pending.id + '/status', 'PATCH', { active: !pending.active })
      setMsg(
        pending.active
          ? 'Account disabled. Its sessions have been revoked.'
          : 'Account enabled. The user can sign in again.',
      )
      setPending(null)
      users.retry()
      audit.retry()
      overview.retry()
    } catch (e) {
      setErr(messageOf(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Intro kicker="Administration / Operations" title="Administrator workspace">
        Review account access, audit events, and database readiness.
      </Intro>
      {overview.error ? (
        <Failure message={overview.error} retry={overview.retry} />
      ) : !overview.data ? (
        <Loading />
      ) : (
        <>
          <div className="stat-grid">
            <div className="stat">
              <UsersRound />
              <span>Registered accounts</span>
              <strong>{overview.data.registered}</strong>
            </div>
            <div className="stat">
              <Activity />
              <span>Active accounts</span>
              <strong>{overview.data.active}</strong>
            </div>
            <div className="stat">
              <Shield />
              <span>Disabled accounts</span>
              <strong>{overview.data.disabled}</strong>
            </div>
          </div>
          <div className="health-line">
            <Database size={16} /> Database {overview.data.database_ready ? 'ready' : 'unavailable'}{' '}
            <span>· {overview.data.administrators} administrator account(s)</span>
          </div>
        </>
      )}
      <div className="view-switch" aria-label="Administration views">
        <button aria-pressed={tab === 'accounts'} onClick={() => setTab('accounts')}>
          <UsersRound size={16} />
          Accounts
        </button>
        <button aria-pressed={tab === 'moderation'} onClick={() => setTab('moderation')}>
          <ClipboardList size={16} />
          Report moderation
        </button>
        <button aria-pressed={tab === 'audit'} onClick={() => setTab('audit')}>
          <ScrollText size={16} />
          Audit events
        </button>
      </div>
      {err && <Notice kind="error">{err}</Notice>}
      {msg && <Notice kind="success">{msg}</Notice>}
      {pending && (
        <div className="confirm">
          <p>
            {pending.active ? 'Disable' : 'Enable'} <strong>{pending.email}</strong>?{' '}
            {pending.active && 'All active sessions will be revoked.'}
          </p>
          <button className="button outline" disabled={busy} onClick={toggle}>
            Confirm {pending.active ? 'disable' : 'enable'}
          </button>
          <button className="button outline" disabled={busy} onClick={() => setPending(null)}>
            Cancel
          </button>
        </div>
      )}
      {tab === 'moderation' ? (
        <ReportList moderation />
      ) : tab === 'accounts' ? (
        <section className="panel">
          <h2>Registered accounts</h2>
          <form
            className="filters"
            onSubmit={(e) => {
              e.preventDefault()
              setQuery(search.trim())
              setUOff(0)
            }}
          >
            <label className="field">
              Name or email
              <input value={search} maxLength={80} onChange={(e) => setSearch(e.target.value)} />
            </label>
            <button className="button outline">Search accounts</button>
            <label className="field">
              Account status
              <select
                value={status}
                onChange={(e) => {
                  setStatus(e.target.value)
                  setUOff(0)
                }}
              >
                <option value="all">All accounts</option>
                <option value="active">Active</option>
                <option value="disabled">Disabled</option>
              </select>
            </label>
            <label className="field">
              Account order
              <select
                value={order}
                onChange={(e) => {
                  setOrder(e.target.value)
                  setUOff(0)
                }}
              >
                <option value="newest">Newest first</option>
                <option value="oldest">Oldest first</option>
              </select>
            </label>
          </form>
          {users.error ? (
            <Failure message={users.error} retry={users.retry} />
          ) : !users.data ? (
            <Loading />
          ) : !users.data.total ? (
            <Empty title="No matching accounts">
              Try a different name, email or account status.
            </Empty>
          ) : (
            <>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Account</th>
                      <th>Role</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.data.items.map((m) => (
                      <tr key={m.id}>
                        <td>
                          <strong>{m.name}</strong>
                          <small>{m.email}</small>
                        </td>
                        <td>{m.role}</td>
                        <td>{m.active ? 'Active' : 'Disabled'}</td>
                        <td>
                          {m.role === 'admin' ? (
                            'CLI managed'
                          ) : (
                            <button
                              className="text-button"
                              onClick={() => {
                                setPending(m)
                                setMsg('')
                              }}
                            >
                              {m.active ? 'Disable' : 'Enable'}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pager offset={uOff} total={users.data.total} size={10} onChange={setUOff} />
            </>
          )}
        </section>
      ) : (
        <section className="panel">
          <h2>Audit events</h2>
          {audit.error ? (
            <Failure message={audit.error} retry={audit.retry} />
          ) : !audit.data ? (
            <Loading />
          ) : audit.data.total ? (
            <>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Action</th>
                      <th>Time</th>
                      <th>Actor / Target IDs</th>
                    </tr>
                  </thead>
                  <tbody>
                    {audit.data.items.map((a) => (
                      <tr key={a.id}>
                        <td>{a.action}</td>
                        <td>{moment(a.created_at)}</td>
                        <td>
                          <small>{a.actor_id || 'Unattributed'}</small>
                          <small>{a.target_id || '—'}</small>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pager offset={aOff} total={audit.data.total} size={10} onChange={setAOff} />
            </>
          ) : (
            <Empty icon={ClipboardList} title="No audit events">
              Security-sensitive actions appear here.
            </Empty>
          )}
        </section>
      )}
    </>
  )
}
export function Admin() {
  return useUser().role === 'admin' ? <AdminWorkspace /> : <Navigate to="/unauthorized" replace />
}
