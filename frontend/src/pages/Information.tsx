import { useResource } from '../useResource'
import { Failure, Loading } from '../components/UI'
import { Link } from 'react-router-dom'
import {
  ArrowUpRight,
  Banknote,
  BookOpen,
  BriefcaseBusiness,
  ChevronDown,
  Fingerprint,
  LockKeyhole,
  MessageSquare,
  Radar,
} from 'lucide-react'
import { Empty, Eyebrow, Intro, More } from '../components/UI'
import { PublicNav, Shell } from '../components/Layout'
import { useSession } from '../session'

const guides = [
  {
    icon: MessageSquare,
    title: 'Unexpected messages',
    text: 'Pause when a sender demands immediate action. Open the organisation’s official app or call a number you already trust to verify the request.',
  },
  {
    icon: Banknote,
    title: 'Payments and UPI requests',
    text: 'Read the payee and amount before approving a payment. A request to enter a UPI PIN to receive money is a warning sign. Keep your PIN and OTP private.',
  },
  {
    icon: BriefcaseBusiness,
    title: 'Recruitment and job offers',
    text: 'Check the role on the employer’s official careers page. Verify any request for a deposit or paid training through an independently obtained contact.',
  },
  {
    icon: Fingerprint,
    title: 'Private scan drafts',
    text: 'Use a short excerpt and remove names, account numbers, passwords, PINs and OTPs. Run analysis sends the excerpt to your server. Saved reports retain detector evidence. Drafts, raw text and images are discarded.',
  },
]
function SafetyContent() {
  return (
    <>
      <Intro kicker="Reference / Safety field guide" title="Safety center">
        Practical checks for everyday digital decisions.
      </Intro>
      <div className="safety-layout">
        <section className="panel guide-list">
          <h2>
            <BookOpen size={19} />
            Field guide
          </h2>
          {guides.map(({ icon: Icon, title, text }, i) => (
            <details key={title} open={i === 0 || undefined}>
              <summary>
                <Icon size={18} />
                {title}
                <ChevronDown size={16} />
              </summary>
              <p>{text}</p>
            </details>
          ))}
        </section>
        <aside className="panel guidance">
          <LockKeyhole size={23} />
          <Eyebrow>Reporting in India</Eyebrow>
          <h2>Money already sent?</h2>
          <p>
            Contact your bank through its official channel. Report suspected financial cyber fraud
            promptly to <strong>1930</strong> or the national portal.
          </p>
          <a className="more" href="https://cybercrime.gov.in/" target="_blank" rel="noreferrer">
            National Cyber Crime Reporting Portal <ArrowUpRight size={15} />
          </a>
          <a
            className="more"
            href="https://www.npci.org.in/fraud-awareness"
            target="_blank"
            rel="noreferrer"
          >
            NPCI fraud awareness <ArrowUpRight size={15} />
          </a>
        </aside>
      </div>
    </>
  )
}
export function Safety() {
  const { user } = useSession()
  return user ? (
    <Shell>
      <SafetyContent />
    </Shell>
  ) : (
    <>
      <PublicNav />
      <main className="wrap public-safety" id="content" tabIndex={-1}>
        <SafetyContent />
      </main>
    </>
  )
}
function FeedStatus() {
  const state = useResource<{
    installed: boolean
    fresh_indicators: number
    indicators: number
    updated: string | null
    fresh: boolean
    rdap: boolean
    web_risk: boolean
  }>('/intelligence/status')
  if (state.error) return <Failure message={state.error} retry={state.retry} />
  if (!state.data) return <Loading />
  const feed = state.data
  return (
    <>
      {feed.installed ? (
        <div className="extracted">
          <h3>{feed.fresh ? 'Current verified snapshot' : 'Snapshot is stale or empty'}</h3>
          <p>
            {feed.fresh_indicators} current of {feed.indicators} verified URL digests ·{' '}
            {feed.updated ? new Date(feed.updated).toLocaleString() : 'No timestamp'}
          </p>
        </div>
      ) : (
        <Empty icon={Radar} title="No indicator feed is connected">
          Offline rules and local model checks are available. A missing feed provides no assurance
          about an address.
        </Empty>
      )}
      <p className="report-meta">
        Registry lookup {feed.rdap ? 'configured' : 'off'} · Google Web Risk{' '}
        {feed.web_risk ? 'configured' : 'off'}
      </p>
    </>
  )
}
export function Intelligence() {
  const references = [
    [
      'Impersonation and urgent payment requests',
      'A caller claiming to represent the police or a government agency may demand money to avoid arrest. Verify the claim through an independently obtained contact.',
      'CERT-In · Advisory CIAD-2024-0050, 24 October 2024',
      'https://www.cert-in.org.in/s2cMainServlet?VLCODE=CIAD-2024-0050&pageid=PUBVLNOTES02',
    ],
    [
      'Recruitment fee scams',
      'An advance fee for a vacancy or an interview is a warning sign. Check the opening on the employer’s own careers page.',
      'CERT-In · Digital Safety Compass, page 10',
      'https://www.cert-in.org.in/PDF/CSH_Booklet25.pdf#page=10',
    ],
    [
      'Payment and UPI fraud',
      'Check what a UPI request authorises. Entering a PIN approves a debit. Receiving a payment does not require sharing your PIN.',
      'National Payments Corporation of India · Fraud awareness',
      'https://www.npci.org.in/fraud-awareness',
    ],
  ]
  return (
    <>
      <Intro kicker="Workspace / Intelligence" title="Threat intelligence">
        Check the coverage of this installation and read official fraud advisories.
      </Intro>
      <section className="panel">
        <h2>
          <Radar size={19} /> Verified indicators
        </h2>
        <FeedStatus />
      </section>
      <section className="panel">
        <h2>Official advisories</h2>
        <ul className="advisories">
          {references.map(([title, description, source, url]) => (
            <li key={url}>
              <a href={url} target="_blank" rel="noreferrer">
                {title} <ArrowUpRight size={14} />
              </a>
              <p>{description}</p>
              <small>{source}</small>
            </li>
          ))}
        </ul>
      </section>
      <section className="inline-guide">
        <p>Explore patterns published by this community’s moderators.</p>
        <More to="/community">Community reports</More>
      </section>
      <Link className="subtle-link" to="/safety">
        Safety center
      </Link>
    </>
  )
}
