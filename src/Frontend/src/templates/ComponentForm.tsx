import { useState, type FormEvent } from 'react'
import { WorkspaceIcon } from '../shared/WorkspaceIcon'
import { errorMessage } from '../shared/http/errors'
import { type FieldType } from './fieldTypes'
import type { ProfileSource, TemplateField, FieldOptions, TemplateFormValues } from './templateTypes'

const types: Record<FieldType, string> = {
  string: 'Текст',
  integer: 'Целое число',
  date: 'Дата',
  choice: 'Выбор из списка',
}

type ComponentFormProps = {
  busy: boolean
  submitLabel: string
  sources: ProfileSource[]
  values?: TemplateFormValues
  onDraftChange: (values: TemplateFormValues) => void
  initial?: TemplateField
  onSave: (options: FieldOptions) => Promise<void>
  onCancel: () => void
}
export function ComponentForm({
  busy,
  submitLabel,
  initial,
  sources,
  values,
  onDraftChange,
  onSave,
  onCancel,
}: ComponentFormProps) {
  const [error, setError] = useState('')

  const [type, setType] = useState<FieldType>((values?.type as FieldType | undefined) ?? initial?.type ?? 'string')
  async function handleComponentSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formData = new FormData(event.currentTarget)
    setError('')
    try {
      await onSave(readFieldOptions(formData, type))
    } catch (error) {
      setError(errorMessage(error))
    }
  }
  return (
    <form
      className="component-form"
      inert={busy}
      onSubmit={handleComponentSubmit}
      onChange={(event) => onDraftChange(Object.fromEntries(new FormData(event.currentTarget)) as TemplateFormValues)}
    >
      <FieldIdentity initial={initial} values={values} />
      <FieldTypePicker {...{ type, setType, sources, initial, values }} />
      <FieldConstraints {...{ initial, values, type }} />
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button disabled={busy} className="primary">
          {submitLabel}
        </button>
        <button disabled={busy} type="button" onClick={onCancel}>
          Отмена
        </button>
      </div>
    </form>
  )
}

function readFieldOptions(formData: FormData, type: FieldType): FieldOptions {
  function readFieldBound(name: string) {
    const value = formData.get(name)
    return value ? Number(value) : undefined
  }

  return {
    label: String(formData.get('label')),
    required: formData.has('required'),
    description: String(formData.get('description') ?? '').trim(),
    type,
    profile_key: String(formData.get('profile_key') ?? ''),
    constraints: {
      min: readFieldBound('min'),
      max: readFieldBound('max'),
      pattern: String(formData.get('pattern') ?? ''),
    },
    options: String(formData.get('options') ?? '')
      .split('\n')
      .map((option) => option.trim())
      .filter(Boolean),
  }
}

function FieldIdentity({ initial, values }: FieldDefaults) {
  return (
    <>
      <label>
        Название поля
        <input
          name="label"
          required
          maxLength={160}
          defaultValue={values?.label ?? initial?.label}
          autoFocus={!initial}
        />
      </label>
      <label>
        Пояснение к полю (необязательно)
        <input name="description" maxLength={500} defaultValue={values?.description ?? initial?.description ?? ''} />
      </label>
      <label className="check-field">
        <input
          type="checkbox"
          name="required"
          defaultChecked={values ? 'required' in values : (initial?.required ?? true)}
        />
        Обязательное поле
      </label>
    </>
  )
}

function FieldTypePicker({
  type,
  setType,
  sources,
  initial,
  values,
}: FieldDefaults & { type: FieldType; setType: (type: FieldType) => void; sources: ProfileSource[] }) {
  const sourceType = type === 'choice' ? 'string' : type
  const compatibleSources = sources.filter((source) => source.type === sourceType)
  return (
    <>
      <label>
        Тип поля
        <select name="type" value={type} onChange={(event) => setType(event.target.value as FieldType)}>
          {(Object.keys(types) as FieldType[]).map((value) => (
            <option key={value} value={value}>
              {types[value]}
            </option>
          ))}
        </select>
      </label>
      <label>
        Источник автозаполнения
        <select name="profile_key" defaultValue={values?.profile_key ?? initial?.profile_key ?? ''}>
          <option value="">Без автозаполнения</option>
          {compatibleSources.map((source) => (
            <option key={source.key} value={source.key}>
              {source.label}
            </option>
          ))}
        </select>
      </label>
    </>
  )
}

type FieldDefaults = Pick<ComponentFormProps, 'initial' | 'values'>
function FieldConstraints({ initial, values, type }: FieldDefaults & { type: FieldType }) {
  if (type === 'choice') {
    return (
      <label>
        Варианты, по одному на строку
        <textarea name="options" rows={3} required defaultValue={values?.options ?? initial?.options?.join('\n')} />
      </label>
    )
  }
  if (type !== 'string' && type !== 'integer') return null

  return (
    <details
      className="field-constraints"
      onInvalidCapture={(event) => {
        event.currentTarget.open = true
      }}
    >
      <summary>
        Ограничения <WorkspaceIcon name="next" />
      </summary>
      <div className="constraint-inputs">
        <div className="field-bounds">
          <label>
            Минимум{type === 'string' && ' символов'}
            <input type="number" name="min" step="1" defaultValue={values?.min ?? initial?.constraints?.min} />
          </label>
          <label>
            Максимум{type === 'string' && ' символов'}
            <input type="number" name="max" step="1" defaultValue={values?.max ?? initial?.constraints?.max} />
          </label>
        </div>
        {type === 'string' && (
          <label>
            Формат (регулярное выражение)
            <input name="pattern" maxLength={300} defaultValue={values?.pattern ?? initial?.constraints?.pattern} />
          </label>
        )}
      </div>
    </details>
  )
}
