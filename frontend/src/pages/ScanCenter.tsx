import { useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { CheckCircle2, ChevronRight, FileImage, Info, LockKeyhole, ScanLine } from 'lucide-react'
import { capabilities, symbols, type Cap, type Report } from '../data'
import { Empty, Intro, Loading, Notice } from '../components/UI'
import { ApiError, messageOf, upload, write } from '../api'
import { ReportView } from './Report'

function inputIssue(cap: Cap, value: string, file: File | null, fileMode: boolean) {
  if (fileMode && file) {
    if (cap.id === 'email') {
      if (!/\.eml$/i.test(file.name)) return 'Choose an .eml message.'
      if (!file.size || file.size > 256 * 1024) return 'Choose a non-empty .eml file up to 256 KiB.'
    } else {
      if (!['image/png', 'image/jpeg'].includes(file.type)) return 'Choose a PNG or JPEG image.'
      if (!file.size || file.size > 5 * 1024 * 1024) return 'Choose a non-empty image up to 5 MiB.'
    }
  } else if (!fileMode && value) {
    if (cap.id === 'url') {
      if (!/^[a-z][\w+.-]*:/i.test(value.trim()) || /[\s\\]/u.test(value.trim()))
        return 'Enter a full website address or URI.'
      if (value.trim().length > 4096) return 'Use up to 4,096 characters.'
    } else if (value.trim().length < 4 || value.length > 12000)
      return 'Use 4–12,000 characters of redacted text.'
  }
  return ''
}

function Draft({ cap }: { cap: Cap }) {
  const [value, setValue] = useState(''),
    [file, setFile] = useState<File | null>(null),
    [eml, setEml] = useState(false)
  const [lookup, setLookup] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(''),
    [report, setReport] = useState<Report | null>(null)
  const key = useRef<string | null>(null),
    working = useRef(false)
  const fileMode = cap.kind === 'file' || eml,
    Icon = symbols[cap.id],
    present = fileMode ? !!file : !!value.trim()
  const issue = inputIssue(cap, value, file, fileMode)
  function edited() {
    key.current = null
    setError('')
    setReport(null)
  }
  async function submit() {
    if (!present || issue || working.current) return
    working.current = true
    setBusy(true)
    setError('')
    try {
      key.current ??= crypto.randomUUID()
      const result =
        fileMode && file
          ? await upload<Report>(
              '/scans/' + cap.id + '/file',
              file,
              cap.id === 'email' ? 'message/rfc822' : file.type,
              key.current,
            )
          : await write<Report>('/scans', 'POST', {
              module: cap.id,
              content: value,
              lookup,
              request_key: key.current,
            })
      setReport(result)
    } catch (e) {
      setError(messageOf(e))
      if (e instanceof ApiError && e.status === 422) key.current = null
    } finally {
      working.current = false
      setBusy(false)
    }
  }
  return (
    <div className="analysis-column">
      <form
        className="panel draft"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        <div className="panel-heading">
          <div className="tile-icon">
            <Icon size={23} />
          </div>
        </div>
        <h2>{cap.name}</h2>
        <p>{cap.description}</p>
        {cap.id === 'email' && (
          <label className="opt-in">
            <input
              type="checkbox"
              checked={eml}
              disabled={busy}
              onChange={(e) => {
                setEml(e.target.checked)
                setFile(null)
                setValue('')
                edited()
              }}
            />
            Upload an .eml file
          </label>
        )}
        <div className="field">
          <label htmlFor="draft-input">{eml ? 'Email message file' : cap.label}</label>
          {fileMode ? (
            <>
              <div className="file-input">
                <FileImage size={22} />
                <input
                  id="draft-input"
                  type="file"
                  disabled={busy}
                  accept={eml ? '.eml,message/rfc822' : 'image/png,image/jpeg'}
                  aria-describedby="draft-help draft-feedback"
                  onChange={(e) => {
                    setFile(e.target.files?.[0] ?? null)
                    edited()
                  }}
                />
              </div>
              <small className="muted">
                {eml ? 'RFC 5322 email · up to 256 KiB' : 'PNG or JPEG · up to 5 MiB and 8 MP'}
              </small>
            </>
          ) : cap.kind === 'url' ? (
            <input
              id="draft-input"
              autoComplete="off"
              spellCheck={false}
              disabled={busy}
              value={value}
              placeholder={cap.placeholder}
              maxLength={4096}
              aria-invalid={!!issue}
              aria-describedby="draft-help draft-feedback"
              onChange={(e) => {
                setValue(e.target.value)
                edited()
              }}
            />
          ) : (
            <textarea
              id="draft-input"
              autoComplete="off"
              spellCheck={false}
              disabled={busy}
              value={value}
              placeholder={cap.placeholder}
              maxLength={12000}
              aria-invalid={!!issue}
              aria-describedby="draft-help draft-feedback"
              onChange={(e) => {
                setValue(e.target.value)
                edited()
              }}
            />
          )}
        </div>
        <div
          id="draft-feedback"
          aria-live="polite"
          className={'draft-feedback ' + (issue ? 'invalid' : '')}
        >
          {present &&
            (issue || (
              <>
                <CheckCircle2 size={15} />
                Input format accepted. Safety has not been assessed.
              </>
            ))}
        </div>
        {cap.id === 'url' && (
          <label className="opt-in">
            <input
              type="checkbox"
              disabled={busy}
              checked={lookup}
              onChange={(e) => {
                setLookup(e.target.checked)
                edited()
              }}
            />
            <span>
              Allow configured external lookups{' '}
              <small>
                Verisign receives the registered domain. Google Web Risk receives the eligible URL,
                including its path. URLs with query parameters stay out of Web Risk.
              </small>
            </span>
          </label>
        )}
        <div className="privacy-note" id="draft-help">
          <LockKeyhole size={17} />
          <span>
            Run analysis sends this input to your ScamShield server. Remove names, passwords, OTPs
            and financial details first.
          </span>
        </div>
        {error && <Notice kind="error">{error}</Notice>}
        <div className="draft-action">
          <button className="button cyan" disabled={!present || !!issue || busy} type="submit">
            <ScanLine size={16} />
            Run analysis
          </button>
          {busy && <Loading>Processing scan…</Loading>}
        </div>
      </form>
      {report && <ReportView report={report} immediate />}
    </div>
  )
}

export function ScanCenter() {
  const { module } = useParams()
  const cap = capabilities.find((c) => c.id === (module ?? 'url'))
  return (
    <>
      <Intro kicker="Workspace / Analysis" title="Scan center">
        Check a suspicious request and see the evidence behind the result.
      </Intro>
      <div className="scan-layout">
        <nav className="panel module-nav" aria-label="Scan modules">
          <h2>Scan modules</h2>
          {capabilities.map((c) => {
            const Icon = symbols[c.id]
            return (
              <Link
                to={'/scan/' + c.id}
                key={c.id}
                aria-current={c.id === cap?.id ? 'page' : undefined}
                className={c.id === cap?.id ? 'selected' : ''}
              >
                <Icon size={18} />
                <span>{c.name}</span>
                <ChevronRight size={14} />
              </Link>
            )
          })}
        </nav>
        {cap ? (
          <Draft key={cap.id} cap={cap} />
        ) : (
          <div className="panel">
            <Empty icon={Info} title="Module not found">
              Select a module from the list to continue.
            </Empty>
          </div>
        )}
      </div>
    </>
  )
}
