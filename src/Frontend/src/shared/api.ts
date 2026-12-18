const HTTP_ERROR_MESSAGES: Partial<Record<number, string>> = {
  400: 'Проверьте введённые данные.', 401: 'Проверьте логин и пароль.', 403: 'Недостаточно прав.',
  404: 'Запись не найдена.', 409: 'Действие уже выполняется.',
}

export type Role = 'Student' | 'Employee' | 'Admin'
export type Account = { id: string; login: string; name: string; initials: string; role: Role; isActive: boolean }
export type Chat = { id: string; title: string; updatedAt: string }
export type FieldType = 'string' | 'integer' | 'date' | 'choice'
export type ChatOption = { label: string; templateId?: string; description?: string }
export type ChatSource = { documentId?: string | null; title: string; pages: number[] }
export type Turn = { id?: number; question: string; answer: string; fileId?: string; documentTitle?: string;
  sources?: ChatSource[]; report?: string; awaitingConfirmation?: boolean; awaitingIntent?: boolean; options?: ChatOption[] }
export type IntentChoice = 'document' | 'question'
export const roles: Record<Role, string> = { Student: 'Студент', Employee: 'Сотрудник', Admin: 'Администратор' }

export function post(body?: unknown): RequestInit {
  return body === undefined ? { method: 'POST' } : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
  }
}

export async function request(path: string, options?: RequestInit) {
  const response = await fetch('/api/' + path, options)
  if (response.ok) return response
  if (response.status === 401 && path !== 'auth/login') window.dispatchEvent(new Event('session-expired'))
  const fallback = response.status === 429
    ? (path.startsWith('auth/') ? 'Слишком много попыток входа.' : 'Сервис занят. Попробуйте чуть позже.')
    : HTTP_ERROR_MESSAGES[response.status]
  const contentType = response.headers.get('content-type') ?? ''
  if (contentType.startsWith('application/json')) {
    const failure = await response.json().catch(() => null)
    if (typeof failure?.detail === 'string') throw new Error(failure.detail)
  }
  const message = contentType.startsWith('text/plain') && await response.text()
  throw new Error(message || fallback || 'Сервис временно недоступен.')
}

export function api<T = void>(path: string, options?: RequestInit): Promise<T>
export async function api(path: string, options?: RequestInit): Promise<unknown> {
  const response = await request(path, options)
  const text = await response.text()
  return text ? JSON.parse(text) : undefined
}


export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Не удалось выполнить операцию.'
}
