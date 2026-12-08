import { Link, useParams } from 'react-router-dom'
import { Activity, ChevronDown, Fingerprint, ScanLine } from 'lucide-react'
import { Failure, Intro, Loading } from '../components/UI'
import { useResource } from '../useResource'
import { moduleName, moment, type Report, type Scan } from '../data'

const sources = {
  rule: 'Deterministic rule',
  model: 'Statistical model',
  reputation: 'External reputation',
  verified_indicator: 'Verified indicator',
  extraction: 'Image extraction',
}
const checks = { off: 'Off', checked: 'Completed', unavailable: 'Unavailable', limited: 'Limited' }

export function ReportView({ report, immediate = false }: { report: Report; immediate?: boolean }) {
  const groups = Array.from(new Set(report.findings.map((f) => f.category)))
  return (
    <section className="panel scan-report" aria-label="Analysis result">
      <div className="panel-heading">
        <h2>
          <Activity size={19} />
          Analysis result
        </h2>
        <span className="phase">{report.quality} analysis</span>
      </div>
      <div className={'assessment ' + report.verdict}>
        <h3>{report.summary}</h3>
        <p>{report.next_step}</p>
      </div>
      <p className="report-meta">
        {moduleName(report.module)} · Engine {report.version}
        {report.finished_at && ' · ' + moment(report.finished_at)}
      </p>
      {immediate && report.preview && (
        <details>
          <summary>
            View processed image <ChevronDown size={14} />
          </summary>
          <img
            className="scan-preview"
            src={report.preview}
            alt="Metadata-free preview of the submitted image"
          />
        </details>
      )}
      {immediate && report.display.length > 0 && (
        <div className="extracted">
          <h3>Extracted details</h3>
          {report.display.map((item) => (
            <p key={item}>{item}</p>
          ))}
        </div>
      )}
      {groups.map((group) => (
        <section className="finding-group" key={group}>
          <h3>{group}</h3>
          {report.findings
            .filter((f) => f.category === group)
            .map((f) => (
              <article key={f.code}>
                <div className="finding-title">
                  <h4>{f.title}</h4>
                  <span className={`phase risk-${f.severity}`}>{f.severity}</span>
                </div>
                <p>{f.explanation}</p>
                <dl>
                  <dt>Evidence</dt>
                  <dd>{f.evidence}</dd>
                  <dt>Source</dt>
                  <dd>
                    {sources[f.source_kind]} · {f.source} · {f.detector} {f.version}
                  </dd>
                  {f.confidence != null && (
                    <>
                      <dt>OCR confidence</dt>
                      <dd>{Math.round(100 * f.confidence)} / 100</dd>
                    </>
                  )}
                  <dt>Limit</dt>
                  <dd>{f.limitations.join(' ')}</dd>
                  <dt>Next step</dt>
                  <dd>{f.action}</dd>
                </dl>
              </article>
            ))}
        </section>
      ))}
      <details open>
        <summary>
          Checks performed <ChevronDown size={14} />
        </summary>
        <ul className="check-list">
          {report.checks.map((c) => (
            <li key={c.name}>
              <strong>{c.name}</strong>
              <span>{checks[c.status]}</span>
              <p>{c.detail}</p>
            </li>
          ))}
        </ul>
      </details>
      {report.limitations.length > 0 && (
        <section className="report-limits">
          <h3>Limits of this scan</h3>
          <ul>
            {report.limitations.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </section>
      )}
      {report.scan_id && (
        <details>
          <summary>Record details</summary>
          <p>
            Scan ID <code>{report.scan_id}</code>
          </p>
        </details>
      )}
      {report.scan_id && (
        <Link
          className="more"
          to={'/community?scan=' + report.scan_id + '&channel=' + report.module}
        >
          Report this pattern
        </Link>
      )}
      {immediate && (
        <div className="report-foot">
          <Fingerprint size={16} />
          {report.scan_id ? (
            <Link to={'/history/' + report.scan_id}>Open saved report</Link>
          ) : (
            'No report was retained. This result is available in this tab.'
          )}
        </div>
      )}
    </section>
  )
}

export function SavedReport() {
  const { id } = useParams()
  const state = useResource<{ record: Scan; analysis: Report | null; finding_count: number }>(
    '/scans/' + id,
  )
  return (
    <>
      <Intro kicker="Workspace / Records" title="Scan report">
        Review the evidence retained for this scan.
      </Intro>
      <Link to="/history" className="subtle-link">
        Back to scan history
      </Link>
      {state.error ? (
        <Failure message={state.error} retry={state.retry} />
      ) : !state.data ? (
        <Loading />
      ) : state.data.analysis ? (
        <ReportView report={state.data.analysis} />
      ) : (
        <section className="panel scan-report">
          <h2>
            <ScanLine size={19} /> {moduleName(state.data.record.module)}
          </h2>
          <p>
            {state.data.record.status === 'pending'
              ? 'This scan is processing.'
              : state.data.record.quality === 'unavailable'
                ? 'Processing was interrupted.'
                : 'This record predates detailed reports.'}
          </p>
          <p>
            {moment(state.data.record.created_at)} · {state.data.record.status}
            {state.data.record.risk ? ' · ' + state.data.record.risk + ' risk' : ''} ·{' '}
            {state.data.finding_count} saved findings
          </p>
          {state.data.record.status === 'pending' && (
            <button className="button outline" onClick={state.retry}>
              Refresh status
            </button>
          )}
        </section>
      )}
    </>
  )
}
