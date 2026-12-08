import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  ArrowUpRight,
  ChartNoAxesColumn,
  History,
  Radar,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import { Empty, Eyebrow, Failure, Intro, Loading, More, Notice, Pager } from '../components/UI'
import {
  capabilities,
  moduleName,
  moment,
  symbols,
  type Page,
  type Scan,
  type Summary,
} from '../data'
import { useUser } from '../session'
import { useResource } from '../useResource'
import { messageOf, write } from '../api'

import RiskChart from '../components/RiskChart'

function ScanList({ items, onDelete }: { items: Scan[]; onDelete?: (id: string) => void }) {
  return (
    <ul className="record-list">
      {items.map((scan) => {
        const Icon = symbols[scan.module]
        return (
          <li key={scan.id}>
            <span className="tile-icon small-tile">
              <Icon size={17} />
            </span>
            <div className="grow">
              <strong>
                <Link to={'/history/' + scan.id}>{moduleName(scan.module)}</Link>
              </strong>
              <small>{moment(scan.created_at)}</small>
            </div>
            <span className={`phase risk-${scan.risk ?? 'unknown'}`}>
              {scan.verdict === 'verified'
                ? 'Verified match'
                : scan.risk
                  ? scan.risk + ' risk'
                  : scan.status}
              {scan.quality === 'partial' ? ' · partial' : ''}
            </span>
            {onDelete && (
              <button
                className="icon-button"
                title="Delete record"
                aria-label={'Delete ' + moduleName(scan.module) + ' record'}
                onClick={() => onDelete(scan.id)}
              >
                <Trash2 size={16} />
              </button>
            )}
          </li>
        )
      })}
    </ul>
  )
}
export function Dashboard() {
  const user = useUser()
  const summary = useResource<Summary>('/dashboard')
  const data = summary.data
  return (
    <div className="dashboard-v4">
      <header className="dashboard-header">
        <div>
          <Eyebrow>Personal workspace</Eyebrow>
          <h1>Security overview</h1>
          <p>
            Welcome back, <strong>{user.display_name}</strong>.
          </p>
        </div>
        <Link to="/scan" className="button cyan">
          New scan <ArrowRight size={17} />
        </Link>
      </header>
      <section className="scan-launch" aria-labelledby="scan-launch-title">
        <div className="launch-heading">
          <div>
            <h2 id="scan-launch-title">What would you like to check?</h2>
            <p>Choose the type of content to inspect before you trust it.</p>
          </div>
        </div>
        <div className="launch-grid">
          {capabilities.map((c) => {
            const Icon = symbols[c.id]
            return (
              <Link key={c.id} to={'/scan/' + c.id} className="launch-item">
                <span className="launch-icon">
                  <Icon size={22} />
                </span>
                <strong>{c.short}</strong>
                <ArrowUpRight size={15} className="launch-arrow" />
              </Link>
            )
          })}
        </div>
        <p className="launch-note">
          Remove passwords, OTPs and financial details before submitting content.
        </p>
      </section>
      {summary.error ? (
        <Failure message={summary.error} retry={summary.retry} />
      ) : !data ? (
        <Loading>Loading scan activity…</Loading>
      ) : (
        <>
          <section aria-labelledby="activity-title" className="activity-overview">
            <div className="section-heading activity-heading">
              <div>
                <h2 id="activity-title">Your activity</h2>
                <p>
                  Retained, completed scans ·{' '}
                  {user.preferences.retention_days
                    ? `${user.preferences.retention_days}-day history`
                    : 'History off'}
                </p>
              </div>
              <More to="/history">View history</More>
            </div>
            <div className="activity-stats">
              <div>
                <span>Completed scans</span>
                <strong>{data.completed}</strong>
              </div>
              <div>
                <span>
                  <i className="risk-dot risk-high" />
                  High risk
                </span>
                <strong>{data.distribution.high}</strong>
              </div>
              <div>
                <span>
                  <i className="risk-dot risk-medium" />
                  Medium risk
                </span>
                <strong>{data.distribution.medium}</strong>
              </div>
              <div>
                <span>
                  <i className="risk-dot risk-low" />
                  Low risk
                </span>
                <strong>{data.distribution.low}</strong>
              </div>
            </div>
          </section>
          <div className="dashboard-grid activity-grid">
            <section className="panel activity-panel">
              <div className="panel-heading">
                <h2>Recent activity</h2>
                <More to="/history">All scans</More>
              </div>
              {data.recent.length ? (
                <ScanList items={data.recent.slice(0, 5)} />
              ) : (
                <Empty icon={History} title="No scan activity yet">
                  Run a scan with history enabled to see its result here.
                </Empty>
              )}
            </section>
            <section className="panel activity-panel">
              <div className="panel-heading">
                <h2>
                  <ChartNoAxesColumn size={18} /> Risk distribution
                </h2>
              </div>
              {data.completed ? (
                <RiskChart distribution={data.distribution} />
              ) : (
                <Empty icon={Radar} title="No risk data yet">
                  A risk breakdown needs at least one completed scan.
                </Empty>
              )}
              <p className="risk-footnote">Low risk is not a guarantee of safety.</p>
            </section>
          </div>
        </>
      )}
      <aside className="dashboard-tip">
        <ShieldCheck size={22} />
        <div>
          <strong>Verify independently.</strong>
          <p>Open the official app or use a trusted contact before making a payment.</p>
        </div>
        <More to="/safety">Safety center</More>
      </aside>
    </div>
  )
}
export function HistoryPage() {
  const user = useUser(),
    [offset, setOffset] = useState(0),
    [pending, setPending] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false),
    [notice, setNotice] = useState(''),
    [error, setError] = useState('')
  const [module, setModule] = useState('')
  const [risk, setRisk] = useState(''),
    [status, setStatus] = useState(''),
    [order, setOrder] = useState('newest'),
    [id, setId] = useState(''),
    [record, setRecord] = useState('')
  const query = new URLSearchParams({ limit: '20', offset: String(offset), order })
  for (const [key, value] of Object.entries({ module, risk, status, record_id: record })) {
    if (value) query.set(key, value)
  }
  const state = useResource<Page<Scan>>('/history?' + query)
  async function remove() {
    if (!pending) return
    setDeleting(true)
    setError('')
    try {
      await write('/history/' + pending, 'DELETE')
      setPending(null)
      setNotice('Scan record deleted.')
      if (offset && state.data?.items.length === 1) setOffset(offset - 20)
      else state.retry()
    } catch (e) {
      setError(messageOf(e))
    } finally {
      setDeleting(false)
    }
  }
  return (
    <>
      <Intro kicker="Workspace / Records" title="Scan history">
        Review the metadata saved to your account. Your history window is{' '}
        {user.preferences.retention_days ? user.preferences.retention_days + ' days' : 'turned off'}
        .
      </Intro>
      {notice && <Notice kind="success">{notice}</Notice>}
      {error && <Notice kind="error">{error}</Notice>}
      {pending && (
        <div className="confirm">
          <p>Delete this record and its associated findings permanently?</p>
          <button className="button danger" disabled={deleting} onClick={remove}>
            Delete record
          </button>
          <button className="button outline" disabled={deleting} onClick={() => setPending(null)}>
            Cancel
          </button>
        </div>
      )}
      <section className="panel">
        <div className="panel-heading">
          <h2>
            <History size={18} />
            Your records
          </h2>
          <More to="/settings">Retention settings</More>
        </div>
        <div className="filters">
          <div className="field">
            <label htmlFor="history-module">Filter by module</label>
            <select
              id="history-module"
              value={module}
              onChange={(e) => {
                setModule(e.target.value)
                setOffset(0)
              }}
            >
              <option value="">All modules</option>
              {capabilities.map((c) => (
                <option value={c.id} key={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <label className="field">
            Risk
            <select
              value={risk}
              onChange={(e) => {
                setRisk(e.target.value)
                setOffset(0)
              }}
            >
              <option value="">All risks</option>
              {['low', 'medium', 'high'].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Scan status
            <select
              value={status}
              onChange={(e) => {
                setStatus(e.target.value)
                setOffset(0)
              }}
            >
              <option value="">All statuses</option>
              {['completed', 'pending', 'failed'].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Scan order
            <select
              value={order}
              onChange={(e) => {
                setOrder(e.target.value)
                setOffset(0)
              }}
            >
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
            </select>
          </label>
        </div>
        <form
          className="filters"
          onSubmit={(e) => {
            e.preventDefault()
            setRecord(id.trim())
            setOffset(0)
          }}
        >
          <label className="field">
            Scan ID
            <input
              value={id}
              placeholder="Exact scan ID"
              pattern="[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
              onChange={(e) => setId(e.target.value)}
            />
          </label>
          <button className="button outline">Search history</button>
          {record && (
            <button
              type="button"
              className="text-button"
              onClick={() => {
                setId('')
                setRecord('')
                setOffset(0)
              }}
            >
              Clear search
            </button>
          )}
        </form>
        {state.error ? (
          <Failure message={state.error} retry={state.retry} />
        ) : !state.data ? (
          <Loading />
        ) : state.data.total ? (
          <>
            <ScanList items={state.data.items} onDelete={setPending} />
            <Pager offset={offset} total={state.data.total} size={20} onChange={setOffset} />
          </>
        ) : (
          <Empty icon={ShieldCheck} title="No saved scans">
            Run a scan with history enabled, or change the search filters.
          </Empty>
        )}
      </section>
    </>
  )
}
