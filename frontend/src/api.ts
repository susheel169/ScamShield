export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

let challenge: Promise<{ token: string }> | null = null
async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch('/api/v1' + path, {
    credentials: 'same-origin',
    cache: 'no-store',
    ...init,
  })
  if (!response.ok) {
    const payload = (await response.json().catch(() => ({}))) as {
      detail?: string
      fields?: Record<string, string>
    }
    if (response.status === 401 && !['/auth/me', '/auth/login'].includes(path)) {
      window.dispatchEvent(new Event('session-expired'))
    }
    const field = Object.values(payload.fields || {})[0]
    throw new ApiError(
      response.status,
      field || payload.detail || 'The request could not be completed.',
    )
  }
  return response.status === 204 ? (undefined as T) : (response.json() as Promise<T>)
}

export const get = <T>(path: string, signal?: AbortSignal) => request<T>(path, { signal })
async function csrf() {
  challenge ??= get<{ token: string }>('/auth/csrf').finally(() => {
    challenge = null
  })
  return (await challenge).token
}
export async function upload<T>(path: string, file: File, mime: string, key: string) {
  return request<T>(path, {
    method: 'POST',
    headers: { 'X-CSRF-Token': await csrf(), 'Content-Type': mime, 'X-Submission-ID': key },
    body: file,
  })
}
export async function write<T>(path: string, method = 'POST', body?: unknown): Promise<T> {
  const token = await csrf()
  return request<T>(path, {
    method,
    headers: { 'X-CSRF-Token': token, 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}
export const messageOf = (err: unknown) =>
  err instanceof ApiError ? err.message : 'Connection interrupted. Please try again.'
