import type { TemplateField, TemplateFormValues } from './templateTypes'

export function fieldFormValues(field: TemplateField): TemplateFormValues {
  const { min, max, pattern } = field.constraints ?? {}
  const values: TemplateFormValues = {
    label: field.label,
    type: field.type,
    description: field.description ?? '',
    profile_key: field.profile_key ?? '',
    min: String(min ?? ''),
    max: String(max ?? ''),
    pattern: pattern ?? '',
    options: field.options?.join('\n') ?? '',
  }
  if (field.required) values.required = 'on'
  return values
}
