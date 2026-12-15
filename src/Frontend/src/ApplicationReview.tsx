import { useEffect, useRef, useState } from 'react'
import { DocumentPreview } from './DocumentPreview'
import { api, post, type FieldType } from './api'
import type { PendingApplication, TextBlock } from './DocumentRecognition'

const CLIPBOARD_WRITE_FAILED = 'Браузер не разрешил копирование в буфер обмена.'

type Value = string | number | null
type Field = { key: string; label?: string; type: FieldType; required: boolean; options: string[] }
export type Extraction = {
  template_id: string; revision: number; fields: Field[]; values: Record<string, Value>
  errors: Record<string, string>; notice: string; source_lines?: Record<string, number[]>
}
type DisplayField = { key: string; caption: string; value: Value }
export type SavedDetails = { id: string; title: string; createdAt: string; fields: DisplayField[]
  source?: { filename: string; contentType: string; transcript: string } | null
}

export function ApplicationReview({ application, update, onSaved }: {
  application: PendingApplication; update: (draft: Extraction) => void; onSaved: () => void
}) {
  const [switchingTo, setSwitchingTo] = useState('')
  const draft = switchingTo ? null : application.extracted
  const ocrText = application.blocks.map(block => block.text).join('\n')
  const [checked, setChecked] = useState(false)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [focused, setFocused] = useState('')
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])

  async function run(label: string, operation: (signal: AbortSignal) => Promise<void>) {
    if (active.current) return
    const controller = new AbortController()
    active.current = controller
    setError(''); setStatus(label)
    try { await operation(controller.signal) }
    catch (e) { if (!controller.signal.aborted) setError((e as Error).message) }
    finally { active.current = null; if (!controller.signal.aborted) setStatus('') }
  }

  function selectTemplate(id: string) {
    const template = application.templates.find(item => item.id === id)
    if (!template || active.current || id === draft?.template_id) return
    setChecked(false); setFocused(''); setSwitchingTo(id)
    void run('Распознаём поля по шаблону «' + template.title + '»…', async signal => {
      try {
        const extracted = await api<Extraction>('recognition/extract', {
          ...post({ template_id: id, revision: template.revision, text: ocrText }), signal
        })
        if (!signal.aborted) update(extracted)
      } catch (e) {
        throw new Error(`Не удалось применить шаблон «${template.title}». ${(e as Error).message}`)
      } finally {
        if (!signal.aborted) setSwitchingTo('')
      }
    })
  }

  function edit(key: string, value: Value) {
    if (!draft) return
    setChecked(false)
    const errors = { ...draft.errors }
    const source_lines = { ...draft.source_lines }
    delete errors[key]
    delete source_lines[key]
    update({ ...draft, values: { ...draft.values, [key]: value }, errors, source_lines })
  }

  function verify() {
    if (checked) { setChecked(false); return }
    if (!draft) return
    void run('Проверяем значения…', async signal => {
      const { template_id, revision, values } = draft
      const result = await api<Extraction>('recognition/validate', { ...post({ template_id, revision, values }), signal })
      if (signal.aborted) return
      update({ ...result, source_lines: draft.source_lines })
      setChecked(Object.keys(result.errors).length === 0)
    })
  }

  function save() {
    if (!draft || !checked) return
    void run('Сохраняем заявление…', async signal => {
      const { template_id, revision, values } = draft
      const body = new FormData()
      body.append('file', application.file)
      body.append('fields', JSON.stringify({ template_id, revision, values }))
      body.append('transcript', ocrText)
      const result = await api<{ id?: string; errors?: Record<string, string> }>(`recognition/${application.id}/source`, {
        body, method: 'PUT', signal
      })
      if (signal.aborted) return
      if (result.errors) { update({ ...draft, errors: result.errors }); setChecked(false) }
      else if (result.id) onSaved()
    })
  }

  const warnings = draft?.fields.flatMap(field => {
    const value = draft.values[field.key]
    const caption = field.label || field.key
    if (field.required && (value == null || value === '')) return [caption + ' — требуется ручное заполнение.']
    return draft.errors[field.key] ? [caption + ' — ' + draft.errors[field.key]] : []
  }) ?? []
  const fields = draft?.fields.map(field => ({ key: field.key, caption: field.label || field.key, value: draft.values[field.key] })) ?? []
  return <section className="application-panel review-panel">
    <h1>Распознавание документа</h1>
    {application.templates.length > 0 && <label className="template-picker">
      {application.extracted ? 'Изменить шаблон' : 'Выбрать шаблон'}
      <select value={switchingTo || draft?.template_id || ''} disabled={!!status} onChange={event => selectTemplate(event.target.value)}>
        <option value="" disabled>Выберите шаблон</option>
        {application.templates.map(t => <option key={t.id} value={t.id}>{t.title}</option>)}
      </select>
    </label>}
    {application.templates.length > 1 && !status && <small className="template-hint">При выборе другого шаблона поля заполнятся заново по тексту заявления.</small>}
    {status && <p role="status">{status}</p>}
    {error && <p role="alert">{error}</p>}
    {!switchingTo && (draft ? draft.notice : application.notice) && <p role="status">{draft ? draft.notice : application.notice}</p>}
    <div className="review-columns">
      <div className="review-column">
        <SourceDocument application={application} draft={draft} focused={focused} />
        {draft && <label className="staff-check">
          <input type="checkbox" checked={checked} disabled={!!status} onChange={verify} />
          Данные проверены сотрудником
        </label>}
      </div>
      {draft && <div className="review-column">
        <fieldset className="review-fields" disabled={!!status} aria-label="Распознанные значения">
          {draft.fields.map(field => <FieldInput key={field.key} field={field} value={draft.values[field.key]}
            error={draft.errors[field.key]} focus={() => setFocused(field.key)} change={value => edit(field.key, value)} />)}
        </fieldset>
        {warnings.length > 0 && <ul className="review-warnings" aria-label="Требуется проверка">
          {warnings.map(warning => <li key={warning}><span aria-hidden="true">⚠</span> {warning}</li>)}
        </ul>}
        <small className="save-notice">Вместе с полями сохранятся исходный файл и распознанный текст.</small>
        <div className="review-actions"><CopyFields fields={fields} disabled={!checked || !!status} />
          <button className="action-primary" disabled={!checked || !!status} onClick={save}>Сохранить заявление</button>
        </div>
      </div>}
    </div>
  </section>
}

function SourceDocument({ application, draft, focused }: { application: PendingApplication; draft: Extraction | null; focused: string }) {
  const markers = fieldMarkers(application.blocks, draft, focused)
  if (application.blocks.some(block => block.corners.length) || !application.blocks.length) {
    return <SourcePhoto file={application.file} markers={markers} />
  }
  return <figure className="source-sheet">
    <figcaption>{application.file.name}</figcaption>
    <div className="source-text">{application.blocks.map((block, index) => {
      const marker = markers.get(block)
      const state = marker?.missing ? 'missing' : 'matched'
      return <div key={index} className={marker ? state + (marker.focused ? ' focused' : '') : ''}>{block.text}</div>
    })}</div>
  </figure>
}

function SourcePhoto({ file, markers }: { file: File; markers: ReturnType<typeof fieldMarkers> }) {
  const [url, setUrl] = useState('')
  const [size, setSize] = useState({ width: 0, height: 0 })
  useEffect(() => {
    const source = URL.createObjectURL(file)
    setUrl(source)
    return () => URL.revokeObjectURL(source)
  }, [file])
  return <figure className="source-sheet"><div>
    {url && <img src={url} alt={file.name} onLoad={event => {
      setSize({ width: event.currentTarget.naturalWidth, height: event.currentTarget.naturalHeight })
    }} />}
    {size.width > 0 && <svg aria-hidden="true" viewBox={`0 0 ${size.width} ${size.height}`}>
      {[...markers].map(([block, marker], i) => <polygon key={i}
        className={(marker.missing ? 'missing' : 'matched') + (marker.focused ? ' focused' : '')}
        points={block.corners.map(([x, y]) => x + ',' + y).join(' ')} />)}
    </svg>}
  </div></figure>
}

function fieldMarkers(blocks: TextBlock[], draft: Extraction | null, focused: string) {
  const markers = new Map<TextBlock, { missing: boolean; focused: boolean }>()
  if (!draft) return markers

  let transcript = ''
  const lines = blocks.map(block => {
    if (transcript) transcript += ' '
    const start = transcript.length
    transcript += normalizeOcrText(block.text)
    return { block, start, end: transcript.length }
  })

  for (const field of draft.fields) {
    const value = draft.values[field.key]
    const missing = field.required && (value == null || value === '')
    const needle = normalizeOcrText(missing ? field.label || field.key : display(value))
    if (!needle) continue
    const sourceLines = draft.source_lines?.[field.key]
    const matches = !missing && sourceLines?.length
      ? sourceLines.map(index => lines[index]).filter(Boolean)
      : matchingLines(needle, transcript, lines)
    for (const { block } of matches) {
      const previous = markers.get(block)
      markers.set(block, {
        missing: missing && (previous?.missing ?? true),
        focused: field.key === focused || previous?.focused === true,
      })
    }
  }
  return markers
}

function matchingLines(needle: string, transcript: string, lines: {block: TextBlock; start: number; end: number}[]) {
  const literal = needle.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}])${literal}(?![\\p{L}\\p{N}])`, 'gu')
  const match = pattern.exec(transcript)
  if (!match || pattern.test(transcript)) return []
  return lines.filter(line => line.end > match.index && line.start < match.index + needle.length)
}

function normalizeOcrText(text: string) {
  return text.toLocaleLowerCase('ru').trim().replace(/\s+/g, ' ')
}

function FieldInput({ field, value, error, focus, change }: {
  field: Field; value: Value; error?: string; focus: () => void; change: (value: Value) => void
}) {
  const isChoice = field.type === 'choice'
  const printed = isChoice && !field.options.includes(String(value)) ? '' : display(value)
  const props = { required: field.required, 'aria-invalid': !!error || field.required && !printed, onFocus: focus }
  return <label>{field.label || field.key}
    {isChoice ? <select {...props} value={printed} onChange={e => change(e.target.value || null)}>
      <option value="">Не распознано</option>
      {field.options.map(option => <option key={option} value={option}>{option}</option>)}
    </select> : <input {...props} value={printed} placeholder="Не распознано" inputMode={field.type === 'integer' ? 'numeric' : 'text'}
      onChange={e => {
        const input = e.target.value
        const integer = field.type === 'integer' && /^-?\d+$/.test(input) && Number.isSafeInteger(Number(input))
        change(input === '' ? null : integer ? Number(input) : input)
      }} />}
  </label>
}

export function SavedApplication({ application }: { application: SavedDetails }) {
  const [preview, setPreview] = useState(false)
  const { source, fields } = application
  const isPhoto = source?.contentType.startsWith('image/')
  const path = `applications/${application.id}/source`
  return <section className="saved-application">
    <div className="application-list-heading">
      <h1>{application.title}</h1>
      <span className="is-checked">Проверено · {new Date(application.createdAt).toLocaleDateString('ru-RU')}</span>
    </div>
    <div className="review-columns">
      <section className="application-panel">
        <div className="application-list-heading"><h2>Исходник</h2>
          {source && <button className="action-primary" onClick={() => setPreview(true)}>Открыть оригинал</button>}
        </div>
        {source ? <>
          <div className="source-filename"><a href={'/api/' + path} download>{source.filename}</a></div>
          {isPhoto && <button className="application-photo" onClick={() => setPreview(true)} aria-label="Увеличить фотографию">
            <img src={'/api/' + path} alt={source.filename} />
          </button>}
          <details className="application-transcript" open={!isPhoto}>
            <summary>Распознанный текст</summary>
            <pre className="original-text">{source.transcript || 'Текст не распознан.'}</pre>
          </details>
          {preview && <DocumentPreview title={source.filename} path={path} format={previewFormat(source.contentType)}
            close={() => setPreview(false)} />}
        </> : <p>Оригинал этого заявления не сохранён.</p>}
      </section>
      <section className="application-panel">
        <div className="application-list-heading"><h2>Проверенные данные</h2><CopyFields fields={fields} /></div>
        <dl>{fields.map(field => <div key={field.key}><dt>{field.caption}</dt><dd>{display(field.value) || '—'}</dd></div>)}</dl>
      </section>
    </div>
  </section>
}

function previewFormat(contentType: string) {
  if (contentType.startsWith('image/')) return 'image'
  if (contentType === 'application/pdf') return 'pdf'
  if (contentType === 'text/plain') return 'text'
  return 'docx'
}

function CopyFields({ fields, disabled = false }: { fields: DisplayField[]; disabled?: boolean }) {
  const [notice, setNotice] = useState('')
  useEffect(() => { setNotice('') }, [disabled])
  async function copy() {
    try {
      await navigator.clipboard.writeText(fields.map(field => field.caption + ': ' + (display(field.value) || '—')).join('\n'))
      setNotice('Данные скопированы.')
    } catch { setNotice(CLIPBOARD_WRITE_FAILED) }
  }
  return <div className="copy-fields"><button disabled={disabled} onClick={copy}
    title="Скопировать проверенные данные" aria-label="Скопировать проверенные данные">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
      <rect x="8" y="8" width="12" height="12" rx="2" /><path d="M16 5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2" />
    </svg>
  </button>
    {notice && <small role="status">{notice}</small>}</div>
}

function display(value: Value): string {
  return value == null ? '' : String(value)
}
