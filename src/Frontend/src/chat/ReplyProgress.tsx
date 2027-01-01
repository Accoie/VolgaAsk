import { useState, type CSSProperties } from 'react'
import type { MessageInput } from './chatCommands'

type ReplyMode = MessageInput['mode']

const phrases: Record<ReplyMode, [string, ...string[]]> = {
  auto: ['Изучаю запрос', 'Ищу документы', 'Собираю информацию', 'Готовлю ответ'],
  question: ['Ищу документы', 'Изучаю материалы', 'Формулирую ответ'],
  document: ['Изучаю запрос', 'Подбираю шаблон', 'Готовлю документ'],
  select: ['Учитываю ваш выбор', 'Проверяю данные', 'Готовлю ответ'],
  keepDraft: ['Возвращаюсь к заполнению'],
  confirmCancellation: ['Отменяю оформление'],
  confirm: ['Готовлю документ', 'Заполняю поля', 'Оформляю файл'],
}

export function ReplyProgress({ mode, status }: { mode: ReplyMode; status: string }) {
  const [index, setIndex] = useState(0)
  const sequence = phrases[mode]
  const text = status || (sequence[index] ?? sequence[0])

  return (
    <div className="reply-progress" role="status" aria-label="Подготовка ответа">
      <span
        key={text}
        aria-hidden="true"
        className={status ? 'reply-phrase' : 'reply-phrase typing'}
        style={{ '--letters': text.length } as CSSProperties}
        onAnimationEnd={() => setIndex((current) => (current + 1) % sequence.length)}
      >
        {text}
      </span>
    </div>
  )
}
