import type { ChatOption, IntentChoice } from './chatTypes'
import { getIntentLabel } from './suggestions'

export type ComposerMode = 'auto' | 'question' | 'document'
export const confirmLabel = 'Создать документ'
export const cancellationLabels = {
  keepDraft: 'Продолжить оформление',
  confirmCancellation: 'Отменить оформление',
}
export type ChatCommand =
  | { kind: 'cancellation'; mode: keyof typeof cancellationLabels }
  | { kind: 'message'; text: string; mode: ComposerMode; reviseFile?: string }
  | { kind: 'template'; template: ChatOption & { templateId: string } }
  | { kind: 'confirm' }
  | { kind: 'select'; option: ChatOption }
  | { kind: 'intent'; choice: IntentChoice }

export type SendMessage = (command: ChatCommand) => Promise<void>

export function buildMessageInput(command: ChatCommand) {
  switch (command.kind) {
    case 'message':
      return { question: command.text.trim(), mode: command.mode, reviseFile: command.reviseFile }
    case 'template':
      return { question: command.template.label, mode: 'document' as const, selectedTemplateId: command.template.templateId }
    case 'cancellation':
      return { question: cancellationLabels[command.mode], mode: command.mode }
    case 'confirm':
      return { question: confirmLabel, mode: 'confirm' as const }
    case 'select':
      return { question: command.option.label, mode: 'select' as const, selectedTemplateId: command.option.templateId }
    case 'intent':
      return { question: getIntentLabel(command.choice), mode: 'auto' as const, choice: command.choice }
  }
}

export type MessageInput = ReturnType<typeof buildMessageInput> & { expectedTurnId?: number }
