import { HTTP_ERROR_MESSAGES, HttpError } from './errors'

export function buildPostOptions(body?: unknown): RequestInit {
  return body === undefined
    ? { method: 'POST' }
    : {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }
}

export async function requestApiResponse(path: string, options?: RequestInit) {
  const response = await fetch('/api/' + path, options)
  if (response.ok) return response
  if (response.status === 401 && path !== 'auth/login') window.dispatchEvent(new Event('session-expired'))
  const fallback = response.status === 429 ? getRateLimitMessage(path) : HTTP_ERROR_MESSAGES[response.status]
  const message = await readErrorMessage(response)
  throw new HttpError(response.status, message || fallback || 'Сервис временно недоступен.')
}

async function readErrorMessage(response: Response) {
  const contentType = response.headers.get('content-type') ?? ''
  if (contentType.startsWith('application/json')) {
    const failure = await response.json().catch(() => null)
    if (typeof failure?.detail === 'string') return failure.detail as string
  }
  if (contentType.startsWith('text/plain')) return response.text()
}

export function requestJson<T = void>(path: string, options?: RequestInit): Promise<T>
export async function requestJson(path: string, options?: RequestInit): Promise<unknown> {
  const response = await requestApiResponse(path, options)
  const text = await response.text()
  return text ? JSON.parse(text) : undefined
}

function getRateLimitMessage(path: string) {
  if (path.startsWith('auth/')) return 'Слишком много попыток входа.'
  return 'Сервис занят. Попробуйте чуть позже.'
}

export function buildPutOptions(body: unknown): RequestInit {
  return { ...buildPostOptions(body), method: 'PUT' }
}

export function downloadBlob(path: string, options?: RequestInit) {
  return requestApiResponse(path, options).then((response) => response.blob())
}
