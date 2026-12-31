import { useState } from 'react'
import { useResource } from '../shared/useResource'
import { WorkspaceIcon as Icon } from '../shared/WorkspaceIcon'
import type { SendMessage } from './chatCommands'
import type { ChatOption } from './chatTypes'

type PublishedTemplate = ChatOption & { templateId: string }
type CatalogProps = { send: SendMessage; busy: boolean }

export function TemplateCatalogButton(props: CatalogProps) {
  const [open, setOpen] = useState(false)
  return (
    <section className="suggestions">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon name="doc" />
        {open ? 'Скрыть шаблоны' : 'Все шаблоны документов'}
      </button>
      {open && <TemplateCatalog {...props} />}
    </section>
  )
}

export function TemplateCatalog({ send, busy }: CatalogProps) {
  const [search, setSearch] = useState('')
  const { value, loading, error, reload } = useResource<PublishedTemplate[]>('chats/templates', 'templates')
  if (loading) return <p role="status">Загружаем шаблоны…</p>
  if (error) return <p role="alert">{error} <button onClick={reload}>Повторить</button></p>
  if (!value?.length) return <p>Пока нет опубликованных шаблонов.</p>

  const term = search.trim().toLocaleLowerCase()
  const matches = value.filter(({ label }) => label.toLocaleLowerCase().includes(term))
  return (
    <section className="suggestions chat-catalog" aria-label="Доступные шаблоны">
      <input type="search" aria-label="Найти шаблон" placeholder="Найти шаблон" value={search}
        onChange={(event) => setSearch(event.target.value)} />
      <div>
        {!matches.length && <p>Нет подходящих шаблонов.</p>}
        {matches.map((template) => (
          <button type="button" key={template.templateId} disabled={busy}
            onClick={() => void send({ kind: 'template', template })}>
            <Icon name="doc" />
            <span>{template.label}</span>
            <Icon name="arrow" />
          </button>
        ))}
      </div>
    </section>
  )
}
