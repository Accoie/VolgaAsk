import { useEffect, useMemo, useRef, useState } from 'react'
import { DocumentPreview } from '../documents/DocumentPreview'
import { extractFields, validateFields, saveApplication, applicationPath } from './recognitionApi'
import { errorMessage } from '../shared/http/errors'
import type { PendingApplication, Field, Value, Extraction, DisplayField, SavedDetails } from './recognitionTypes'
import { SourceDocument } from './SourceDocument'
import { display } from './recognitionTypes'

const CLIPBOARD_WRITE_FAILED = 'Браузер не разрешил копирование в буфер обмена.'

type ReviewProps = {
  application: PendingApplication
  update: (draft: Extraction) => void
  onSaved: () => void
}

function useReview({ application, update, onSaved }: ReviewProps) {
  const [switchingTo, setSwitchingTo] = useState('')
  const draft = switchingTo ? null : application.extracted
  const ocrText = useMemo(() => application.blocks.map((block) => block.text).join('\n'), [application.blocks])
  const { status, error, active, run } = useReviewRequest()
  const [focused, setFocused] = useState('')
  function selectTemplate(id: string) {
    const template = application.templates.find((item) => item.id === id)
    if (!template || active.current || id === draft?.template_id) return
    setChecked(false)
    setFocused('')
    setSwitchingTo(id)
    void run('Распознаём поля по шаблону «' + template.title + '»…', async (signal) => {
      try {
        const extracted = await extractFields(template, ocrText, signal)
        if (!signal.aborted) update(extracted)
      } catch (e) {
        throw new Error(`Не удалось применить шаблон «${template.title}». ${errorMessage(e)}`)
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

  const { checked, setChecked, verify, save } = useValidation({ application, update, onSaved, draft, run, ocrText })
  return { draft, focused, setFocused, selectTemplate, edit, checked, verify, save, status, error, switchingTo }
}

export function ApplicationReview(props: ReviewProps) {
  const { application } = props
  const review = useReview(props)
  const { draft, focused, selectTemplate, checked, verify, status, error, switchingTo } = review
  const notice = draft ? draft.notice : application.notice
  return (
    <section className="application-panel review-panel">
      <h1>Распознавание документа</h1>
      {application.templates.length > 0 && (
        <label className="template-picker">
          {application.extracted ? 'Изменить шаблон' : 'Выбрать шаблон'}
          <select
            value={switchingTo || draft?.template_id || ''}
            disabled={!!status}
            onChange={(event) => selectTemplate(event.target.value)}
          >
            <option value="" disabled>
              Выберите шаблон
            </option>
            {application.templates.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title}
              </option>
            ))}
          </select>
        </label>
      )}
      {application.templates.length > 1 && !status && (
        <small className="template-hint">При выборе другого шаблона поля заполнятся заново по тексту заявления.</small>
      )}
      {status && <p role="status">{status}</p>}
      {error && <p role="alert">{error}</p>}
      {!switchingTo && notice && <p role="status">{notice}</p>}
      <div className="review-columns">
        <div className="review-column">
          <SourceDocument application={application} draft={draft} focused={focused} />
          {draft && (
            <label className="staff-check">
              <input type="checkbox" checked={checked} disabled={!!status} onChange={verify} />
              Данные проверены сотрудником
            </label>
          )}
        </div>
        {draft && <ReviewFields draft={draft} review={review} />}
      </div>
    </section>
  )
}

function FieldInput({
  field,
  value,
  error,
  focus,
  change,
}: {
  field: Field
  value: Value
  error?: string
  focus: () => void
  change: (value: Value) => void
}) {
  const isChoice = field.type === 'choice'
  const printed = isChoice && !field.options.includes(String(value)) ? '' : display(value)
  const props = { required: field.required, 'aria-invalid': !!error || (field.required && !printed), onFocus: focus }
  return (
    <label>
      {field.label || field.key}
      {isChoice ? (
        <select {...props} value={printed} onChange={(e) => change(e.target.value || null)}>
          <option value="">Не распознано</option>
          {field.options.map((option) => (
            <option key={option} value={option}>
              {option}
            </option>
          ))}
        </select>
      ) : (
        <input
          {...props}
          value={printed}
          placeholder="Не распознано"
          inputMode={field.type === 'integer' ? 'numeric' : 'text'}
          onChange={(e) => {
            const input = e.target.value
            change(readInputValue(input, field))
          }}
        />
      )}
    </label>
  )
}

export function SavedApplication({ application }: { application: SavedDetails }) {
  const { fields } = application
  return (
    <section className="saved-application">
      <div className="application-list-heading">
        <h1>{application.title}</h1>
        <span className="is-checked">Проверено · {new Date(application.createdAt).toLocaleDateString('ru-RU')}</span>
      </div>
      <div className="review-columns">
        <SavedSource application={application} />
        <section className="application-panel">
          <div className="application-list-heading">
            <h2>Проверенные данные</h2>
            <CopyFields fields={fields} />
          </div>
          <dl>
            {fields.map((field) => (
              <div key={field.key}>
                <dt>{field.caption}</dt>
                <dd>{display(field.value) || '—'}</dd>
              </div>
            ))}
          </dl>
        </section>
      </div>
    </section>
  )
}

function previewFormat(contentType: string) {
  if (contentType.startsWith('image/')) return 'image'
  if (contentType === 'application/pdf') return 'pdf'
  if (contentType === 'text/plain') return 'text'
  return 'docx'
}

function CopyFields({ fields, disabled = false }: { fields: DisplayField[]; disabled?: boolean }) {
  const [notice, setNotice] = useState('')
  useEffect(() => {
    setNotice('')
  }, [disabled])
  async function copy() {
    try {
      await navigator.clipboard.writeText(
        fields.map((field) => field.caption + ': ' + (display(field.value) || '—')).join('\n')
      )
      setNotice('Данные скопированы.')
    } catch {
      setNotice(CLIPBOARD_WRITE_FAILED)
    }
  }
  return (
    <div className="copy-fields">
      <button
        disabled={disabled}
        onClick={copy}
        title="Скопировать проверенные данные"
        aria-label="Скопировать проверенные данные"
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
          <rect x="8" y="8" width="12" height="12" rx="2" />
          <path d="M16 5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2" />
        </svg>
      </button>
      {notice && <small role="status">{notice}</small>}
    </div>
  )
}

function useReviewRequest() {
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])

  async function run(label: string, operation: (signal: AbortSignal) => Promise<void>) {
    if (active.current) return
    const controller = new AbortController()
    active.current = controller
    setError('')
    setStatus(label)
    try {
      await operation(controller.signal)
    } catch (e) {
      if (!controller.signal.aborted) setError(errorMessage(e))
    } finally {
      active.current = null
      if (!controller.signal.aborted) setStatus('')
    }
  }
  return { status, error, active, run }
}

function useValidation({
  application,
  update,
  onSaved,
  draft,
  run,
  ocrText,
}: ReviewProps & {
  draft: Extraction | null
  run: ReturnType<typeof useReviewRequest>['run']
  ocrText: string
}) {
  const [checked, setChecked] = useState(false)
  function verify() {
    if (checked) {
      setChecked(false)
      return
    }
    if (!draft) return
    void run('Проверяем значения…', async (signal) => {
      const result = await validateFields(draft, signal)
      if (signal.aborted) return
      update({ ...result, source_lines: draft.source_lines })
      setChecked(Object.keys(result.errors).length === 0)
    })
  }

  function save() {
    if (!draft || !checked) return
    void run('Сохраняем заявление…', async (signal) => {
      const result = await saveApplication(application, draft, ocrText, signal)
      if (signal.aborted) return
      if (result.errors) {
        update({ ...draft, errors: result.errors })
        setChecked(false)
      } else if (result.id) onSaved()
    })
  }
  return { checked, setChecked, verify, save }
}

function ReviewFields({ draft, review }: { draft: Extraction; review: ReturnType<typeof useReview> }) {
  const { setFocused, edit, save, checked, status } = review
  const warnings = draft.fields.flatMap((field) => {
    const value = draft.values[field.key]
    const caption = field.label || field.key
    if (field.required && (value == null || value === '')) return [caption + ' — требуется ручное заполнение.']
    return draft.errors[field.key] ? [caption + ' — ' + draft.errors[field.key]] : []
  })
  const fields = draft.fields.map((field) => ({
    key: field.key,
    caption: field.label || field.key,
    value: draft.values[field.key] ?? null,
  }))
  return (
    <div className="review-column">
      <fieldset className="review-fields" disabled={!!status} aria-label="Распознанные значения">
        {draft.fields.map((field) => (
          <FieldInput
            key={field.key}
            field={field}
            value={draft.values[field.key] ?? null}
            error={draft.errors[field.key]}
            focus={() => setFocused(field.key)}
            change={(value) => edit(field.key, value)}
          />
        ))}
      </fieldset>
      {warnings.length > 0 && (
        <ul className="review-warnings" aria-label="Требуется проверка">
          {warnings.map((warning) => (
            <li key={warning}>
              <span aria-hidden="true">⚠</span> {warning}
            </li>
          ))}
        </ul>
      )}
      <small className="save-notice">Вместе с полями сохранятся исходный файл и распознанный текст.</small>
      <div className="review-actions">
        <CopyFields fields={fields} disabled={!checked || !!status} />
        <button className="action-primary" disabled={!checked || !!status} onClick={save}>
          Сохранить заявление
        </button>
      </div>
    </div>
  )
}

const signedInteger = /^-?\d+$/
function readInputValue(input: string, field: Field): Value {
  if (!input) return null
  if (field.type !== 'integer' || !signedInteger.test(input)) return input
  const value = Number(input)
  return Number.isSafeInteger(value) ? value : input
}

function SavedSource({ application }: { application: SavedDetails }) {
  const [preview, setPreview] = useState(false)
  const { source } = application
  const isPhoto = source?.contentType.startsWith('image/')
  const path = applicationPath(application.id) + '/source'
  return (
    <section className="application-panel">
      <div className="application-list-heading">
        <h2>Исходник</h2>
        {source && (
          <button className="action-primary" onClick={() => setPreview(true)}>
            Открыть оригинал
          </button>
        )}
      </div>
      {source ? (
        <>
          <div className="source-filename">
            <a href={'/api/' + path} download>
              {source.filename}
            </a>
          </div>
          {isPhoto && (
            <button className="application-photo" onClick={() => setPreview(true)} aria-label="Увеличить фотографию">
              <img src={'/api/' + path} alt={source.filename} />
            </button>
          )}
          <details className="application-transcript" open={!isPhoto}>
            <summary>Распознанный текст</summary>
            <pre className="original-text">{source.transcript || 'Текст не распознан.'}</pre>
          </details>
          {preview && (
            <DocumentPreview
              title={source.filename}
              path={path}
              format={previewFormat(source.contentType)}
              close={() => setPreview(false)}
            />
          )}
        </>
      ) : (
        <p>Оригинал этого заявления не сохранён.</p>
      )}
    </section>
  )
}
