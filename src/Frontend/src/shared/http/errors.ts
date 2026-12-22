export const HTTP_ERROR_MESSAGES: Partial<Record<number, string>> = {
  400: 'Проверьте введённые данные.',
  401: 'Проверьте логин и пароль.',
  403: 'Недостаточно прав.',
  404: 'Запись не найдена.',
  409: 'Действие уже выполняется.',
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : 'Не удалось выполнить операцию.'
}

export class HttpError extends Error {
  constructor(
    readonly status: number,
    message: string
  ) {
    super(message)
  }
}

export function canRetry(error: unknown) {
  if (!(error instanceof HttpError)) return error instanceof TypeError
  return error.status >= 500 || error.status === 408 || error.status === 429
}
