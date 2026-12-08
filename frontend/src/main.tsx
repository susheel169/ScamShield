import { lazy, Suspense, useEffect, useRef } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes, useLocation } from 'react-router-dom'
import '@fontsource/dm-sans/latin-400.css'
import '@fontsource/dm-sans/latin-500.css'
import '@fontsource/dm-sans/latin-600.css'
import '@fontsource/ibm-plex-mono/latin-500.css'
import { RequireAuth, Shell } from './components/Layout'
import { SessionProvider } from './session'
import { AuthPage, Landing, StatusPage } from './pages/Public'
import { Loading } from './components/UI'
const Dashboard = lazy(() => import('./pages/Dashboard').then((m) => ({ default: m.Dashboard })))
const HistoryPage = lazy(() =>
  import('./pages/Dashboard').then((m) => ({ default: m.HistoryPage })),
)
const SavedReport = lazy(() => import('./pages/Report').then((m) => ({ default: m.SavedReport })))
const ScanCenter = lazy(() => import('./pages/ScanCenter').then((m) => ({ default: m.ScanCenter })))
const Intelligence = lazy(() =>
  import('./pages/Information').then((m) => ({ default: m.Intelligence })),
)
const Safety = lazy(() => import('./pages/Information').then((m) => ({ default: m.Safety })))
const ProfilePage = lazy(() => import('./pages/Account').then((m) => ({ default: m.ProfilePage })))
const SettingsPage = lazy(() =>
  import('./pages/Account').then((m) => ({ default: m.SettingsPage })),
)
const Admin = lazy(() => import('./pages/Admin').then((m) => ({ default: m.Admin })))
import './style.css'

const Community = lazy(() => import('./pages/Community').then((m) => ({ default: m.Community })))
function App() {
  const location = useLocation()
  const firstRender = useRef(true)
  useEffect(() => {
    if (location.hash) {
      document.getElementById(location.hash.slice(1))?.scrollIntoView()
    } else if (!firstRender.current) {
      window.scrollTo(0, 0)
      document.getElementById('content')?.focus({ preventScroll: true })
    }
    firstRender.current = false
    const titles: Record<string, string> = {
      login: 'Sign in',
      register: 'Create account',
      dashboard: 'Security overview',
      scan: 'Scan center',
      history: 'Scan history',
      intelligence: 'Threat intelligence',
      community: 'Community reports',
      safety: 'Safety center',
      profile: 'User profile',
      settings: 'Settings',
      admin: 'Administration',
      unauthorized: 'Access restricted',
    }
    document.title =
      (titles[location.pathname.split('/')[1]] ?? 'Digital fraud prevention') + ' · ScamShield'
  }, [location.pathname, location.hash])
  return (
    <>
      <a className="skip-link" href="#content">
        Skip to content
      </a>
      <Suspense fallback={<Loading>Opening page…</Loading>}>
        <Routes>
          <Route index element={<Landing />} />
          <Route path="login" element={<AuthPage key="login" />} />
          <Route path="register" element={<AuthPage key="register" register />} />
          <Route path="safety" element={<Safety />} />
          <Route path="unauthorized" element={<StatusPage forbidden />} />
          <Route element={<RequireAuth />}>
            <Route element={<Shell />}>
              <Route path="dashboard" element={<Dashboard />} />
              <Route path="scan/:module?" element={<ScanCenter />} />
              <Route path="history" element={<HistoryPage />} />
              <Route path="history/:id" element={<SavedReport />} />
              <Route path="intelligence" element={<Intelligence />} />
              <Route path="community" element={<Community />} />
              <Route path="profile" element={<ProfilePage />} />
              <Route path="settings" element={<SettingsPage />} />
              <Route path="admin" element={<Admin />} />
            </Route>
          </Route>
          <Route path="*" element={<StatusPage />} />
        </Routes>
      </Suspense>
    </>
  )
}
createRoot(document.getElementById('root')!).render(
  <BrowserRouter useTransitions={false}>
    <SessionProvider>
      <App />
    </SessionProvider>
  </BrowserRouter>,
)
