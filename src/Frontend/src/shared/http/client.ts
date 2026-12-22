import { HTTP_ERROR_MESSAGES, HttpError } from './errors'

export function post(body?: unknown): RequestInit {
  return body === undefined
    ? { method: 'POST' }
    : {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }
}

export async function request(path: string, options?: RequestInit) {
  const response = await fetch('/api/' + path, options)
  if (response.ok) return response
  if (response.status === 401 && path !== 'auth/login') window.dispatchEvent(new Event('session-expired'))
  const fallback = response.status === 429 ? rateLimitMessage(path) : HTTP_ERROR_MESSAGES[response.status]
  const contentType = response.headers.get('content-type') ?? ''
  if (contentType.startsWith('application/json')) {
    const failure = await response.json().catch(() => null)
    if (typeof failure?.detail === 'string') throw new HttpError(response.status, failure.detail)
  }
  const message = contentType.startsWith('text/plain') && (await response.text())
  throw new HttpError(response.status, message || fallback || 'Сервис временно недоступен.')
}

export function api<T = void>(path: string, options?: RequestInit): Promise<T>
export async function api(path: string, options?: RequestInit): Promise<unknown> {
  const response = await request(path, options)
  const text = await response.text()
  return text ? JSON.parse(text) : undefined
}

function rateLimitMessage(path: string) {
  if (path.startsWith('auth/')) return 'Слишком много попыток входа.'
  return 'Сервис занят. Попробуйте чуть позже.'
}

export function put(body: unknown): RequestInit {
  return { ...post(body), method: 'PUT' }
}

export function download(path: string, options?: RequestInit) {
  return request(path, options).then((response) => response.blob())
}
