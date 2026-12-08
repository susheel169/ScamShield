import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { ApiError, get, messageOf } from './api'
import type { User } from './data'

type State = {
  user: User | null
  busy: boolean
  error: string
  setUser: (u: User | null) => void
  reload: () => void
}
const Session = createContext<State | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const reload = useCallback(() => setRevision((v) => v + 1), [])
  useEffect(() => {
    const ctrl = new AbortController()
    setBusy(true)
    setError('')
    get<User>('/auth/me', ctrl.signal)
      .then(setUser)
      .catch((e) => {
        if (!ctrl.signal.aborted && !(e instanceof ApiError && e.status === 401))
          setError(messageOf(e))
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setBusy(false)
      })
    return () => ctrl.abort()
  }, [revision])
  useEffect(() => {
    const expired = () => setUser(null)
    window.addEventListener('session-expired', expired)
    return () => window.removeEventListener('session-expired', expired)
  }, [])
  const theme = user?.preferences.theme ?? 'light'
  useEffect(() => {
    const media = matchMedia('(prefers-color-scheme: light)')
    const apply = () => {
      document.documentElement.dataset.theme =
        theme === 'system' ? (media.matches ? 'light' : 'dark') : theme
    }
    apply()
    media.addEventListener('change', apply)
    return () => media.removeEventListener('change', apply)
  }, [theme])
  return (
    <Session.Provider value={{ user, busy, error, setUser, reload }}>{children}</Session.Provider>
  )
}
export function useSession() {
  const session = useContext(Session)
  if (!session) throw new Error('Session context unavailable')
  return session
}
export function useUser() {
  const { user } = useSession()
  if (!user) throw new Error('This page requires an account')
  return user
}
