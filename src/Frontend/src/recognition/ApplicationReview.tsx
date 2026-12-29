import { useEffect, useMemo, useRef, useState } from 'react'
import { DocumentPreview } from '../documents/DocumentPreview'
import { extractFields, validateFields, saveApplication, buildApplicationPath } from './recognitionApi'
import { errorMessage } from '../shared/http/errors'
import type {
  PendingApplication,
  ApplicationField,
  ApplicationFieldValue,
  FieldExtraction,
  SavedApplicationField,
  SavedApplicationDetails,
} from './recognitionTypes'
import { SourceDocument } from './SourceDocument'
import { formatFieldValue } from './recognitionTypes'

const CLIPBOARD_WRITE_FAILED = 'Браузер не разрешил копирование в буфер обмена.'

type ApplicationReviewProps = {
  application: PendingApplication
  onUpdateFields: (draft: FieldExtraction) => void
  onSaved: () => void
}

function useApplicationReview({ application, onUpdateFields, onSaved }: ApplicationReviewProps) {
  const [switchingTo, setSwitchingTo] = useState('')
  const draft = switchingTo ? null : application.extracted
  const ocrText = useMemo(() => application.blocks.map((block) => block.text).join('\n'), [application.blocks])
  const { status, error, reviewRequestRef, runReviewRequest } = useReviewRequest()
  const [focused, setFocused] = useState('')
  function selectTemplate(id: string) {
    const template = application.templates.find((item) => item.id === id)
    if (!template || reviewRequestRef.current || id === draft?.template_id) return
    setChecked(false)
    setFocused('')
    setSwitchingTo(id)
    void runReviewRequest('Распознаём поля по шаблону «' + template.title + '»…', async (signal) => {
      try {
        const extracted = await extractFields(template, ocrText, signal)
        if (!signal.aborted) onUpdateFields(extracted)
      } catch (error) {
        throw new Error(`Не удалось применить шаблон «${template.title}». ${errorMessage(error)}`)
      } finally {
        if (!signal.aborted) setSwitchingTo('')
      }
    })
  }

  function editFieldValue(key: string, value: ApplicationFieldValue) {
    if (!draft) return
    setChecked(false)
    onUpdateFields(updateFieldValue(draft, key, value))
  }

  const { checked, setChecked, validateDraft, saveReviewedApplication } = useApplicationValidation({
    application,
    onUpdateFields,
    onSaved,
    draft,
    runReviewRequest,
    ocrText,
  })
  return {
    draft,
    focused,
    setFocused,
    selectTemplate,
    editFieldValue,
    checked,
    validateDraft,
    saveReviewedApplication,
    status,
    error,
    switchingTo,
  }
}

export function ApplicationReview(props: ApplicationReviewProps) {
  const { application } = props
  const review = useApplicationReview(props)
  const { draft, focused, checked, validateDraft, status, error, switchingTo } = review
  const notice = draft ? draft.notice : application.notice
  return (
    <section className="application-panel review-panel">
      <h1>Распознавание документа</h1>
      <TemplatePicker application={application} review={review} />
      {status && <p role="status">{status}</p>}
      {error && <p role="alert">{error}</p>}
      {!switchingTo && notice && <p role="status">{notice}</p>}
      <div className="review-columns">
        <div className="review-column">
          <SourceDocument application={application} draft={draft} focused={focused} />
          {draft && (
            <label className="staff-check">
              <input type="checkbox" checked={checked} disabled={!!status} onChange={validateDraft} />
              Данные проверены сотрудником
            </label>
          )}
        </div>
        {draft && <ReviewFields draft={draft} review={review} />}
      </div>
    </section>
  )
}

function ApplicationFieldInput({
  field,
  value,
  error,
  onFocus,
  onChange,
}: {
  field: ApplicationField
  value: ApplicationFieldValue
  error?: string
  onFocus: () => void
  onChange: (value: ApplicationFieldValue) => void
}) {
  const isChoice = field.type === 'choice'
  const printed = isChoice && !field.options.includes(String(value)) ? '' : formatFieldValue(value)
  const props = { required: field.required, 'aria-invalid': !!error || (field.required && !printed), onFocus }
  return (
    <label>
      {field.label || field.key}
      {isChoice ? (
        <select {...props} value={printed} onChange={(event) => onChange(event.target.value || null)}>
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
          onChange={(event) => {
            const input = event.target.value
            onChange(parseFieldValue(input, field))
          }}
        />
      )}
    </label>
  )
}

export function SavedApplication({ application }: { application: SavedApplicationDetails }) {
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
            <CopyApplicationFields fields={fields} />
          </div>
          <dl>
            {fields.map((field) => (
              <div key={field.key}>
                <dt>{field.caption}</dt>
                <dd>{formatFieldValue(field.value) || '—'}</dd>
              </div>
            ))}
          </dl>
        </section>
      </div>
    </section>
  )
}

function getPreviewFormat(contentType: string) {
  if (contentType.startsWith('image/')) return 'image'
  if (contentType === 'application/pdf') return 'pdf'
  if (contentType === 'text/plain') return 'text'
  return 'docx'
}

function CopyApplicationFields({ fields, disabled = false }: { fields: SavedApplicationField[]; disabled?: boolean }) {
  const [notice, setNotice] = useState('')
  async function copyFieldValues() {
    try {
      await navigator.clipboard.writeText(
        fields.map((field) => field.caption + ': ' + (formatFieldValue(field.value) || '—')).join('\n')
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
        onClick={() => void copyFieldValues()}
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
  const reviewRequestRef = useRef<AbortController | null>(null)
  useEffect(() => () => reviewRequestRef.current?.abort(), [])

  async function runReviewRequest(label: string, operation: (signal: AbortSignal) => Promise<void>) {
    if (reviewRequestRef.current) return
    const controller = new AbortController()
    reviewRequestRef.current = controller
    setError('')
    setStatus(label)
    try {
      await operation(controller.signal)
    } catch (error) {
      if (!controller.signal.aborted) setError(errorMessage(error))
    } finally {
      reviewRequestRef.current = null
      if (!controller.signal.aborted) setStatus('')
    }
  }
  return { status, error, reviewRequestRef, runReviewRequest }
}

function useApplicationValidation({
  application,
  onUpdateFields,
  onSaved,
  draft,
  runReviewRequest,
  ocrText,
}: ApplicationReviewProps & {
  draft: FieldExtraction | null
  runReviewRequest: ReturnType<typeof useReviewRequest>['runReviewRequest']
  ocrText: string
}) {
  const [checked, setChecked] = useState(false)
  function validateDraft() {
    if (checked) {
      setChecked(false)
      return
    }
    if (!draft) return
    void runReviewRequest('Проверяем значения…', async (signal) => {
      const result = await validateFields(draft, signal)
      if (signal.aborted) return
      onUpdateFields({ ...result, source_lines: draft.source_lines })
      setChecked(Object.keys(result.errors).length === 0)
    })
  }

  function saveReviewedApplication() {
    if (!draft || !checked) return
    void runReviewRequest('Сохраняем заявление…', async (signal) => {
      const result = await saveApplication(application, draft, ocrText, signal)
      if (signal.aborted) return
      if (result.errors) {
        onUpdateFields({ ...draft, errors: result.errors })
        setChecked(false)
      } else if (result.id) onSaved()
    })
  }
  return { checked, setChecked, validateDraft, saveReviewedApplication }
}

function ReviewFields({ draft, review }: { draft: FieldExtraction; review: ReturnType<typeof useApplicationReview> }) {
  const { setFocused, editFieldValue, saveReviewedApplication, checked, status } = review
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
          <ApplicationFieldInput
            key={field.key}
            field={field}
            value={draft.values[field.key] ?? null}
            error={draft.errors[field.key]}
            onFocus={() => setFocused(field.key)}
            onChange={(value) => editFieldValue(field.key, value)}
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
        <CopyApplicationFields key={String(!checked || !!status)} fields={fields} disabled={!checked || !!status} />
        <button className="action-primary" disabled={!checked || !!status} onClick={saveReviewedApplication}>
          Сохранить заявление
        </button>
      </div>
    </div>
  )
}

const signedInteger = /^-?\d+$/
function parseFieldValue(input: string, field: ApplicationField): ApplicationFieldValue {
  if (!input) return null
  if (field.type !== 'integer' || !signedInteger.test(input)) return input
  const value = Number(input)
  return Number.isSafeInteger(value) ? value : input
}

function SavedSource({ application }: { application: SavedApplicationDetails }) {
  const [preview, setPreview] = useState(false)
  const { source } = application
  const isPhoto = source?.contentType.startsWith('image/')
  const path = buildApplicationPath(application.id) + '/source'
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
              format={getPreviewFormat(source.contentType)}
              onClose={() => setPreview(false)}
            />
          )}
        </>
      ) : (
        <p>Оригинал этого заявления не сохранён.</p>
      )}
    </section>
  )
}

function updateFieldValue(draft: FieldExtraction, key: string, value: ApplicationFieldValue) {
  const errors = { ...draft.errors }
  const source_lines = { ...draft.source_lines }
  delete errors[key]
  delete source_lines[key]
  return { ...draft, values: { ...draft.values, [key]: value }, errors, source_lines }
}

function TemplatePicker({ application, review }: {
  application: ApplicationReviewProps['application']
  review: ReturnType<typeof useApplicationReview>
}) {
  const { status, selectTemplate, switchingTo, draft } = review
  return (
    <>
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
            {application.templates.map((template) => (
              <option key={template.id} value={template.id}>
                {template.title}
              </option>
            ))}
          </select>
        </label>
      )}
      {application.templates.length > 1 && !status && (
        <small className="template-hint">При выборе другого шаблона поля заполнятся заново по тексту заявления.</small>
      )}
    </>
  )
}
