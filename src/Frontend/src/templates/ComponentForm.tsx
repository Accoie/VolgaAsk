import { useState, type FormEvent } from 'react'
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
  sources: ProfileSource[]
  values?: TemplateFormValues
  onDraftChange: (values: TemplateFormValues) => void
  initial?: TemplateField
  onSave: (options: FieldOptions) => Promise<void>
  onCancel: () => void
}
export function ComponentForm({ initial, sources, values, onDraftChange, onSave, onCancel }: ComponentFormProps) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const [type, setType] = useState<FieldType>((values?.type as FieldType | undefined) ?? initial?.type ?? 'string')
  async function handleComponentSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formData = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      await onSave(readFieldOptions(formData, type))
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form
      className="component-form"
      onSubmit={handleComponentSubmit}
      onChange={(event) => onDraftChange(Object.fromEntries(new FormData(event.currentTarget)) as TemplateFormValues)}
    >
      <FieldIdentity initial={initial} values={values} />
      <FieldTypePicker {...{ type, setType, sources, initial, values }} />
      <FieldConstraints {...{ initial, values, type }} />
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button disabled={busy} className="primary">
          {initial ? 'Применить' : 'Создать'}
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
    question: String(formData.get('question') ?? ''),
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
      {' '}
      <label>
        Название поля
        <input name="label" required maxLength={160} defaultValue={values?.label ?? initial?.label} autoFocus />
      </label>
      <label>
        Вопрос заявителю (необязательно)
        <input name="question" maxLength={500} defaultValue={values?.question ?? initial?.question ?? ''} />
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
      {' '}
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
  const allowOptions = type === 'choice'
  const allowBounds = type === 'string' || type === 'integer'
  if (!allowBounds && !allowOptions) return null
  return (
    <fieldset>
      <legend>Ограничения</legend>
      {allowBounds && (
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
      )}
      {type === 'string' && (
        <label>
          Формат (регулярное выражение)
          <input name="pattern" maxLength={300} defaultValue={values?.pattern ?? initial?.constraints?.pattern} />
        </label>
      )}
      {allowOptions && (
        <label>
          Варианты, по одному на строку
          <textarea name="options" rows={3} required defaultValue={values?.options ?? initial?.options?.join('\n')} />
        </label>
      )}
    </fieldset>
  )
}
