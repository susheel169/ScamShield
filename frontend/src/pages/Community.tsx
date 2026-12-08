import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Empty, Failure, Intro, Loading, Notice, Pager } from '../components/UI'
import { ApiError, messageOf, write } from '../api'
import { capabilities, moduleName, moment, type ModuleId, type Page } from '../data'
import { useResource } from '../useResource'
import patterns from '../../../shared/report-patterns.json'

type Row = {
  id: string
  category: string
  channel: ModuleId | null
  state: 'submitted' | 'in_review' | 'closed'
  disposition: string | null
  revision: number
  created_at: string
}
type Detail = {
  report: Row
  finding_codes: string[]
  events: { decision: string; reason: string | null; created_at: string }[]
  has_scan: boolean
  own_report: boolean
}
const label = (key: string) => patterns[key as keyof typeof patterns] ?? key.replaceAll('_', ' ')
const status = (row: Row) => label(row.disposition || row.state)
const categories = Object.entries(patterns).map(([id, name]) => (
  <option key={id} value={id}>
    {name}
  </option>
))
const reasons: Record<string, string> = {
  pattern_consistent: 'Reported pattern is consistent',
  insufficient_evidence: 'Insufficient evidence',
  duplicate: 'Duplicate report',
  outside_scope: 'Outside the reporting scope',
  needs_review: 'Further review required',
}
function Submission({ onDone }: { onDone: () => void }) {
  const [params] = useSearchParams()
  const initial = capabilities.find((c) => c.id === params.get('channel'))?.id ?? 'message'
  const [channel, setChannel] = useState<ModuleId>(initial),
    [pattern, setPattern] = useState(''),
    [share, setShare] = useState(false)
  const [key, setKey] = useState(() => crypto.randomUUID()),
    [busy, setBusy] = useState(false),
    [error, setError] = useState('')
  const scan = params.get('scan')
  function changed() {
    setKey(crypto.randomUUID())
    setError('')
  }
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await write('/community/reports', 'POST', {
        channel,
        category: pattern,
        request_key: key,
        scan_id: scan && share && channel === initial ? scan : null,
      })
      onDone()
    } catch (e) {
      setError(messageOf(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="panel">
      <h2>Report an incident</h2>
      <p>
        Choose the channel and the pattern you observed. Reports go to a moderator. Keep names,
        contact details and payment information private.
      </p>
      <form className="community-form" onSubmit={submit}>
        <label className="field">
          Where did it happen?
          <select
            value={channel}
            onChange={(e) => {
              setChannel(e.target.value as ModuleId)
              setShare(false)
              changed()
            }}
          >
            {capabilities.map((c) => (
              <option key={c.id} value={c.id}>
                {c.short}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Observed pattern
          <select
            required
            value={pattern}
            onChange={(e) => {
              setPattern(e.target.value)
              changed()
            }}
          >
            <option value="">Choose a pattern</option>
            {categories}
          </select>
        </label>
        {scan && channel === initial && (
          <label className="check-share">
            <input
              type="checkbox"
              checked={share}
              onChange={(e) => {
                setShare(e.target.checked)
                changed()
              }}
            />
            Share this saved scan’s finding codes with moderators while the scan is retained.
          </label>
        )}
        {error && <Notice kind="error">{error}</Notice>}
        <button className="button cyan" disabled={busy}>
          {busy ? 'Submitting…' : 'Submit report'}
        </button>
      </form>
    </section>
  )
}
function Review({ id, onChange }: { id: string; onChange: () => void }) {
  const detail = useResource<Detail>('/admin/community/' + id)
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [reason, setReason] = useState('insufficient_evidence'),
    [msg, setMsg] = useState('')
  async function decide(action: string, why: string | null) {
    if (!detail.data || busy) return
    setError('')
    setMsg('')
    setBusy(true)
    try {
      await write('/admin/community/' + id + '/decision', 'POST', {
        action,
        reason: why,
        revision: detail.data.report.revision,
      })
      setMsg('Decision saved.')
      detail.retry()
      onChange()
    } catch (e) {
      setError(messageOf(e))
      if (e instanceof ApiError && e.status === 409) {
        detail.retry()
        onChange()
      }
    } finally {
      setBusy(false)
    }
  }
  if (detail.error) return <Failure message={detail.error} retry={detail.retry} />
  if (!detail.data) return <Loading>Loading report details…</Loading>
  const { report, events, finding_codes, has_scan, own_report } = detail.data
  return (
    <section className="panel">
      <h2>Review report</h2>
      <p>
        {label(report.category)} · {report.channel ? moduleName(report.channel) : 'Earlier report'}{' '}
        · {status(report)}
      </p>
      <h3>Shared evidence</h3>
      <p>
        {has_scan
          ? finding_codes.length
            ? finding_codes.join(', ')
            : 'The retained scan has no finding codes.'
          : 'No retained scan evidence is shared.'}
      </p>
      {own_report ? (
        <p>Another moderator must review your submission.</p>
      ) : report.disposition === 'withdrawn' ? (
        <p>The reporter withdrew this submission.</p>
      ) : (
        <div className="review-actions">
          {report.state === 'submitted' ? (
            <button
              className="button outline"
              disabled={busy}
              onClick={() => decide('review', null)}
            >
              Start review
            </button>
          ) : report.state === 'in_review' ? (
            <>
              {report.channel && Object.hasOwn(patterns, report.category) && (
                <button
                  className="button cyan"
                  disabled={busy}
                  onClick={() => decide('publish', 'pattern_consistent')}
                >
                  Publish pattern count
                </button>
              )}
              <label className="field">
                Reason for dismissal
                <select value={reason} onChange={(e) => setReason(e.target.value)}>
                  {['insufficient_evidence', 'duplicate', 'outside_scope'].map((r) => (
                    <option key={r} value={r}>
                      {reasons[r]}
                    </option>
                  ))}
                </select>
              </label>
              <button
                className="button outline"
                disabled={busy}
                onClick={() => decide('dismiss', reason)}
              >
                Dismiss report
              </button>
            </>
          ) : (
            <button
              className="button outline"
              disabled={busy}
              onClick={() => decide('reopen', 'needs_review')}
            >
              Reopen review
            </button>
          )}
        </div>
      )}
      {error && <Notice kind="error">{error}</Notice>}
      {msg && <Notice kind="success">{msg}</Notice>}
      {!!events.length && (
        <>
          <h3>Decision history</h3>
          <ul>
            {events.map((event, i) => (
              <li key={i}>
                {moment(event.created_at)} · {label(event.decision)}
                {event.reason && ' · ' + (reasons[event.reason] ?? label(event.reason))}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
export function ReportList({ moderation = false }: { moderation?: boolean }) {
  const [state, setState] = useState(''),
    [category, setCategory] = useState(''),
    [order, setOrder] = useState(moderation ? 'oldest' : 'newest'),
    [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState(''),
    [pending, setPending] = useState<Row | null>(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [msg, setMsg] = useState('')
  const query = new URLSearchParams({ order, offset: String(offset), limit: '10' })
  if (state) query.set('state', state)
  if (category) query.set('category', category)
  const list = useResource<Page<Row>>(
    (moderation ? '/admin/community' : '/community/reports') + '?' + query,
  )
  async function withdraw() {
    if (!pending || busy) return
    setBusy(true)
    setError('')
    try {
      await write('/community/reports/' + pending.id + '/withdraw', 'POST', {
        revision: pending.revision,
      })
      setMsg('Report withdrawn.')
      setPending(null)
      setOffset(0)
      list.retry()
    } catch (e) {
      setError(messageOf(e))
      if (e instanceof ApiError && e.status === 409) {
        setPending(null)
        list.retry()
      }
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <section className="panel">
        <h2>{moderation ? 'Moderation queue' : 'Your reports'}</h2>
        <div className="filters">
          <label className="field">
            Report state
            <select
              value={state}
              onChange={(e) => {
                setState(e.target.value)
                setOffset(0)
              }}
            >
              <option value="">All states</option>
              <option value="submitted">Submitted</option>
              <option value="in_review">In review</option>
              <option value="closed">Closed</option>
            </select>
          </label>
          <label className="field">
            Pattern filter
            <select
              value={category}
              onChange={(e) => {
                setCategory(e.target.value)
                setOffset(0)
              }}
            >
              <option value="">All patterns</option>
              {categories}
            </select>
          </label>
          <label className="field">
            Report order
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
        {error && <Notice kind="error">{error}</Notice>}
        {msg && <Notice kind="success">{msg}</Notice>}
        {pending && (
          <div className="confirm">
            <p>Withdraw this report and remove its contribution to reviewed patterns?</p>
            <button className="button outline" disabled={busy} onClick={withdraw}>
              Confirm withdrawal
            </button>
            <button className="button outline" disabled={busy} onClick={() => setPending(null)}>
              Cancel
            </button>
          </div>
        )}
        {list.error ? (
          <Failure message={list.error} retry={list.retry} />
        ) : !list.data ? (
          <Loading>Loading reports…</Loading>
        ) : list.data.items.length ? (
          <>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Pattern</th>
                    <th>State</th>
                    <th>Submitted</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {list.data.items.map((r) => (
                    <tr key={r.id}>
                      <td>
                        {label(r.category)}
                        <small>{r.channel ? moduleName(r.channel) : 'Earlier report'}</small>
                      </td>
                      <td>{status(r)}</td>
                      <td>{moment(r.created_at)}</td>
                      <td>
                        {moderation ? (
                          <button className="text-button" onClick={() => setSelected(r.id)}>
                            Review
                          </button>
                        ) : r.disposition !== 'withdrawn' ? (
                          <button
                            className="text-button"
                            onClick={() => {
                              setPending(r)
                              setMsg('')
                            }}
                          >
                            Withdraw
                          </button>
                        ) : (
                          '—'
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager size={10} total={list.data.total} offset={offset} onChange={setOffset} />
          </>
        ) : (
          <Empty title="No matching reports">
            Reports matching these filters will appear here.
          </Empty>
        )}
      </section>
      {moderation && selected && <Review key={selected} id={selected} onChange={list.retry} />}
    </>
  )
}
function Reviewed() {
  const state = useResource<{
    total: number
    items: { category: string; channel: ModuleId; count: number }[]
  }>('/community/summary')
  return (
    <section className="panel">
      <h2>Reviewed patterns</h2>
      <p>
        Counts include published community reports. They describe reported behaviour and cannot
        verify a person, service or URL.
      </p>
      {state.error ? (
        <Failure message={state.error} retry={state.retry} />
      ) : !state.data ? (
        <Loading />
      ) : !state.data.total ? (
        <Empty title="No published reports">
          Counts will appear after a moderator publishes a reviewed report.
        </Empty>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Pattern</th>
                <th>Channel</th>
                <th>Published reports</th>
              </tr>
            </thead>
            <tbody>
              {state.data.items.map((r) => (
                <tr key={r.category + r.channel}>
                  <td>{label(r.category)}</td>
                  <td>{moduleName(r.channel)}</td>
                  <td>{r.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
export function Community() {
  const [tab, setTab] = useState('Report an incident'),
    [msg, setMsg] = useState('')
  return (
    <>
      <Intro kicker="Workspace / Community" title="Community reports">
        Share a scam pattern for review and follow your report.
      </Intro>
      <div className="view-switch" aria-label="Community views">
        {['Report an incident', 'Your reports', 'Reviewed patterns'].map((t) => (
          <button
            key={t}
            aria-pressed={tab === t}
            onClick={() => {
              setTab(t)
              setMsg('')
            }}
          >
            {t}
          </button>
        ))}
      </div>
      {msg && <Notice kind="success">{msg}</Notice>}
      {tab === 'Report an incident' ? (
        <Submission
          onDone={() => {
            setMsg('Report submitted for review.')
            setTab('Your reports')
          }}
        />
      ) : tab === 'Your reports' ? (
        <ReportList />
      ) : (
        <Reviewed />
      )}
    </>
  )
}
