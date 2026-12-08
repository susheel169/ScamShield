import { useEffect, useState } from 'react'
import { get, messageOf } from './api'

export function useResource<T>(path: string | null) {
  const [version, setVersion] = useState(0)
  const [state, setState] = useState<{ data?: T; error?: string; key: string; version: number }>({
    key: '',
    version: -1,
  })
  useEffect(() => {
    if (!path) return
    const ctrl = new AbortController()
    get<T>(path, ctrl.signal)
      .then((data) => {
        if (!ctrl.signal.aborted) setState({ data, key: path, version })
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) setState({ error: messageOf(e), key: path, version })
      })
    return () => ctrl.abort()
  }, [path, version])
  return {
    ...(state.key === path && state.version === version ? state : {}),
    retry: () => setVersion((v) => v + 1),
  }
}
