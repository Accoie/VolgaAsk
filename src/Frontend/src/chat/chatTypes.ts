export type Chat = { id: string; title: string; updatedAt: string }
export type ChatOption = { label: string; templateId?: string; description?: string }
export type ChatSource = { documentId?: string | null; title: string; pages: number[] }
export type ReviewState = 'NotRequested' | 'Pending' | 'Completed' | 'Failed'
export type Turn = {
  id?: number
  activeFileId?: string
  question: string
  answer: string
  fileId?: string
  documentTitle?: string
  sources?: ChatSource[]
  report?: string | null
  reviewState?: ReviewState
  awaitingConfirmation?: boolean
  awaitingCancellation?: boolean
  showTemplateCatalog?: boolean
  awaitingIntent?: boolean
  options?: ChatOption[]
}
export type IntentChoice = 'document' | 'question'
