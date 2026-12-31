import { useQueryClient } from '@tanstack/react-query'
import { historyKey } from './useChatHistory'
import { useState } from 'react'
import { usePolling } from '../shared/usePolling'
import { fetchDocumentReview, requestDocumentReview, type DocumentReviewStatus } from './chatApi'
import { errorMessage } from '../shared/http/errors'
import type { Turn } from './chatTypes'
import { DocumentPreview } from '../documents/DocumentPreview'
import { MarkdownText } from './MarkdownText'

import { WorkspaceIcon } from '../shared/WorkspaceIcon'
import './DocumentCard.css'

type DocumentCardProps = { chatId: string; turn: Turn; busy: boolean; canRevise: boolean; onRevise: () => void }
type Review = ReturnType<typeof useDocumentReview>

export function DocumentCard({ chatId, turn, busy, canRevise, onRevise }: DocumentCardProps) {
  const [preview, setPreview] = useState(false)
  const path = `chats/${chatId}/files/${turn.fileId}`
  const review = useDocumentReview(chatId, path + '/review', turn)
  const title = turn.documentTitle || 'Документ'
  return (
    <section className="document-card">
      <div className="document-summary">
        <DocumentThumbnail title={title} onOpen={() => setPreview(true)} />
        <div className="document-info">
          <h3>{title}</h3>
          <small className="document-meta">
            <span><WorkspaceIcon name="check" />Документ готов</span>
            DOCX
          </small>
          <div className="actions">
            <a href={'/api/' + path} download>
              <WorkspaceIcon name="download" />Скачать DOCX
            </a>
            {canRevise && (
              <button type="button" disabled={busy} onClick={onRevise}>
                <WorkspaceIcon name="edit" />Доработать
              </button>
            )}
            {review.available && (
              <button type="button" className="document-check" onClick={() => void review.submitReviewRequest()}>
                <WorkspaceIcon name="auto" />
                {review.failed ? 'Повторить проверку' : 'Проверить формулировки'}
              </button>
            )}
          </div>
          {review.available && (
            <small className="document-privacy">
              <WorkspaceIcon name="shield" />Волгатех проверит ответы в контексте бланка. GigaChat получит только названия полей и типы ошибок.
            </small>
          )}
        </div>
      </div>
      <ReviewResult review={review} />
      {preview && <DocumentPreview path={path} title={title} onClose={() => setPreview(false)} />}
    </section>
  )
}

function DocumentThumbnail({ title, onOpen }: { title: string; onOpen: () => void }) {
  return (
    <button type="button" className="document-thumbnail" aria-label="Предпросмотр" title="Предпросмотр" onClick={onOpen}>
      <span className="document-sheet" aria-hidden="true">
        <strong>{title}</strong>
      </span>
      <WorkspaceIcon name="preview" />
    </button>
  )
}

function ReviewResult({ review }: { review: Review }) {
  if (review.pending) {
    return (
      <div className="document-review loading" role="status">
        <span className="spinner" />
        Проверяем документ…
      </div>
    )
  }
  if (review.error) {
    return (
      <div className="document-review" role="alert">
        {review.error}
        {review.retry && <button onClick={review.retry}>Повторить запрос статуса</button>}
      </div>
    )
  }
  if (!review.report) return null
  return (
    <div className="document-review">
      <h4>Результат проверки</h4>
      <MarkdownText text={review.report} />
      <small>Замечания ИИ носят предварительный характер.</small>
    </div>
  )
}

const reviewIntervalMs = 3000
function isReviewPending(status: DocumentReviewStatus) {
  return status.state === 'Pending'
}

function useDocumentReview(chatId: string, path: string, turn: Turn) {
  const client = useQueryClient()
  const [result, setResult] = useState<DocumentReviewStatus>()
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const initial = result ?? { state: turn.reviewState ?? 'NotRequested', report: turn.report }
  const poll = usePolling({
    path: initial.state === 'Pending' ? path : null,
    load: fetchDocumentReview,
    pending: isReviewPending,
    intervalMs: reviewIntervalMs,
  })
  const status = poll.value ?? initial

  async function submitReviewRequest() {
    setSending(true)
    setError('')
    try {
      const status = await requestDocumentReview(path)
      void client.invalidateQueries({ queryKey: historyKey(chatId) })
      poll.reload()
      if (status.state === 'NotRequested') throw new Error('Проверка этого файла недоступна.')
      setResult(status)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setSending(false)
    }
  }

  return { submitReviewRequest, ...reviewPresentation(status, poll, sending, error) }
}

function reviewPresentation(
  status: DocumentReviewStatus,
  poll: { error?: string; reload: () => void },
  sending: boolean,
  error: string
) {
  const pending = status.state === 'Pending' && !poll.error
  const failed = status.state === 'Failed'
  const report = status.state === 'Completed' ? status.report : null
  const available = !sending && !pending && !report && !poll.error
  return {
    report,
    failed,
    pending: sending || pending,
    available,
    retry: poll.error ? poll.reload : undefined,
    error: poll.error || error || reviewFailure(status, sending),
  }
}

function reviewFailure(status: DocumentReviewStatus, sending: boolean) {
  if (sending || status.state !== 'Failed') return null
  return status.report
}
